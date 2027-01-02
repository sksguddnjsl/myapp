# -*- coding: utf-8 -*-
"""
main_trading.py
코스피 투자주체(개인/외국인/기관) 순매수 동향과 지수 흐름을 신호로, 장중(기본 09:30~15:20)에
KODEX 200(069500) ↔ KODEX 200선물인버스(114800)를 교체매매하고 15:25에 전량 청산(당일 청산)합니다.

매매 방식(대시보드 "매매 방식"에서 복수 선택, 각자 전용 원장으로 병행):
  개별 / 다수결 / 2개 조합 / 유사도 최고 / 지수반등 / B8b(일중범위 돌파+3주체 투표) / A10b(신고·신저 근접+3표 중 2표) / V(외국인+기관 합 vs 지수 괴리 역추세, 개인반전확인: H9청산·H11컷)
  - 신호/체결은 strategy_ledger.json(전략별 원장)에 기록하고, 계좌와 대조해 불일치 시 신규 매매를 멈춥니다.
  - B8b/A10b는 1분 표본 이력(intraday_similarity_history_YYYY-MM-DD.jsonl 저널, .json은 스냅샷)으로 판단합니다.

⭐ 2026-11-22(3): 개인 반대매매 앙상블 계열(pce/pcs/pcw/pcm/pcn/pc8)에 '설정별 최소 보유'(hold_min) 추가 - 리포트 cons_split v1.13.80~88 의 앙상블은 설정(W)마다 최소 보유 30분(진입 슬롯부터 30분 안에는 반대 신호 전환 보류)을 적용하는데 기존 앙상블 코드에는 이 규칙이 없어 pcm/pcn/pc8 이 리포트 후보와 달랐다. pcm/pcn/pc8 은 기본 30분(리포트와 같음), pce/pcs/pcw 는 기본 0(끔, 종전 동작 그대로 - 비교군 유지). 값은 고정값 설정의 <전략>.hold_min(분, 0=끔)이며 다음 거래일부터 반영. 리포트 38거래일 순손익 기준(앙상블+일치): 최소 보유 없음(=10분) 순 +2,183·MDD -411 → 30분 순 +2,386·MDD -312. 같은 표본 사후 비교이므로 가상매매로 새 거래일 20일 이상 확인 후 실매매 전환.
⭐ 2026-11-23: 조합1위(cc1)→5종1위·조합3(cc3)→3종1위로 이름 변경, 4종1위(top4)에 SW 4종1위 교체 레그(sw4c/sw4x) 추가(5종1위의 sw1c/sw1x 와 같은 구성) + 4종1위 리포트통계(rb-14). 대시보드 표시 순서는 5종→4종→3종.
⭐ 2026-11-22(2): 조합1위(cc1=5종1위)·조합3(cc3=3종1위)·4종1위(top4) 시작시각 3분할 진입 추가 - 10:00 고정수량 1/3 → 10:05 2/3 → 10:10 전량(CC1_RAMP, 비우면 끔). 신호·청산 규칙은 그대로, 위험관리5는 대시보드에서 cc1 개별 항목을 0으로 둘 것.
⭐ 2026-11-22: SW + 개인 반대매매 게이트 2종 실매매 추가(리포트 cons_split v1.13.85) - swpgc/swpgx(PC게이트, 10:00 시작) / swpghc/swpghx(PC게이트+전환, 09:50 C7 풀 비중→10:00 판정). 10:00 SW 판정(상승=롱·하락=인버스)과 개인 반대매매가 그 시각 들고 있을 방향(W 45분 개인 순매수 변화의 반대, 09:50 슬롯→없으면 10:00 슬롯)이 어긋난 '충돌일'에만 SW 레그 비중을 SWPC_GATE_SCALE(기본 0.5, 0=생략)배로 줄인다. 데드존·PC 무방향일은 기본 SW 와 같다. 기존 SW·PC 전략 동작은 바꾸지 않으며 새 키 4개는 기본 꺼짐(가상매매 권장).
⭐ 2026-11-21(2): 개인 반대매매 개선 후보 3종 실매매 추가(리포트 cons_split v1.13.84) - pcm(앙상블 W30·45·60 + 지수 모멘텀 일치) / pcn(pcm + 설정별 상관>0 중지) / pc8(8창 앙상블 W30~70 + 일치). 신호·수량 조절은 기존 앙상블(kind=pce)과 같은 코드를 쓰고 일치(mom_match)만 켠다. 전략번호 기본값 pcm 1 / pcn 2 / pc8 3 / pce 4 / pcs 5 / pcw 6 / pcf 7 / top4 8. 설정은 고정값 설정의 pcm.* / pcn.* / pc8.* 항목. 기본값은 꺼짐(가상매매).
⭐ 2026-11-21: 개인 반대매매 앙상블 3종 실매매 추가 - pce(앙상블) / pcs(앙상블+중지) / pcw(앙상블+비례). 개인 수급 관찰 W(30·45·60분) x 상관 관찰 L(20·30·45분) 9설정을 같은 비중으로 평균한 순노출로 매매한다(순노출 방향 = 롱/인버스, 크기 = 고정수량 x |순노출|, 설정이 바뀌어 순노출이 변하면 같은 방향 안에서도 부분 청산/추가 매수로 수량을 맞춘다). 전략번호 기본값을 1부터 다시 부여: pce 1 / pcs 2 / pcw 3 / pcf 4 / top4 5. 설정은 고정값 설정의 pce.* / pcs.* / pcw.* 항목.
⭐ 2026-11-20(2): 개인 반대매매(pcf)에 '지수 모멘텀 일치'(mom_match, 기본 ON) 추가 - 개인 반대 신호가 지수 직전 mom_window분(0=개인 관찰 길이와 같음) 등락 방향과 같을 때만 신규 진입·전환하고, 다르면 보유 유지(리포트 cons_split v1.13.82 의 '일치 신호'와 같은 정의). 끄려면 고정값 설정 pcf.mom_match 를 off.
⭐ 2026-11-20: 개인 반대매매(pcf, 전략번호 1) 추가 - 직전 30분 개인 순매수 반대 방향 / 지수·개인 상관>0 이면 신규·전환 중지(보유 유지) / 최소 보유 30분 / 일 손실한도 150bp(on/off). 설정은 고정값 설정의 pcf.* 항목.
⭐ 2026-11-01: 실매매 수량 "일괄 적용" + "전략별 개별 적용" - get_trade_qty(symbol, key=전략키)가 대시보드 per_strategy(개별값, 종목별 선택)를 우선하고 없으면 일괄값을 쓴다(가상매매는 종전대로 측정용 고정수량).
⭐ 2026-10-18: 전략별 개별 설정(시작시각/파라미터)과 최적값 자동 재계산은 strategy_params.py 가 담당합니다(같은 폴더에 두세요).
  - 전략별 시작시각/파라미터는 strategy_params.json(또는 대시보드 strategy_params)로 지정, "최적값 사용" 스위치(use_optimal)가 ON 인 전략만 최적값을 씁니다.
  - 최적값은 장 종료 후(15:45~) 이력 파일이 늘 때마다 백그라운드로 재계산되어 strategy_optimal.json / strategy_optimal_report.txt 에 저장됩니다.

[v5.33 - 2026-10-25 추가]
  1) 코드에 고정돼 있던 전략 설정값을 전부 설정으로 열었다(B8b/A10b/S4/S5U/지수반등/A8/A7a/V 계열 + X 확인 필터 9종의 기준값). 값은 대시보드 설정의 "tuning" 또는
     같은 폴더의 strategy_tuning.json(첫 실행 때 기본값 견본 자동 생성)에서 바꾼다. 범위 밖 값은 그 항목만 무시. 전략별 파라미터와 같이 하루 단위로 고정(다음 거래일부터 반영).
     X 기준값: XF_Z(0.5) / XF_BOOST(2배) / XF_CUT(0.5배) / XF_SPREAD(3틱) / XF_SPREAD_GOOD(1틱) / XF_RNG(0.9) / XF_MAX_AGE_SEC / XF_Z_WINDOW / XF_Z_MIN_N.
  2) 수량 배수 처리 방식 XF_CUT_QTY_MODE: floor1(종전: 내림, 최소 1주) / round1(반올림) / skip(고정수량이 작아 배수<1 을 못 지키면 그 진입을 건너뜀).
  3) 개장이 밀린 날(수능일 등) X 중립 구간: 점검 결과 원인은 "09:00 기준 격자"가 아니라 z 계산에 필요한 표본 수(XF_Z_MIN_N=15개 변화값 + I분)였다 - 정상일도 개장 후 같은 시간만큼 중립이고,
     격자 기준을 실제 개장 시각으로 옮겨도 신호 값이 신/구 동일해서(정상일/지연일 합성 자료 비교) 코드는 바꾸지 않았다. 중립 구간을 줄이려면 XF_Z_MIN_N / XF_Z_WINDOW 를 설정에서 조절(표본이 적을수록 z 가 불안정).
  ※ 대시보드 입력 화면: simple_dashboard_server_v2.py 의 "고정값 설정" 칸에서 바꾼다(봇이 항목 목록을 /api/tuning_registry 로 보내 화면을 만든다). 서버를 못 쓰면 strategy_tuning.json 을 쓴다.

[v5.32 - 2026-10-20 추가]  (⚠️ kis_client_v2.py v2.5 와 함께 사용 - v5.31 자체 점검에서 찾은 결함 수정)
  1) 스레드 감시/저장 정지 스필(_bg_supervise)이 매매 스레드에서 돌아, 매매 스레드가 체결 대기/청산에 묶이면 감시도 멈췄다 -> 전용 watchdog 스레드(KIS 호출 없음)로 이동.
     정지 중 스필은 60초 1회였던 것을 WATCHDOG_TICK_SEC 마다 갱신(정지 중 쌓인 줄 노출 시간 단축). watchdog 자체는 매매 루프가 죽었는지만 확인해 재기동.
  2) 장 마감 후 분봉: 일부 항목만 성공해도 '완료'로 처리돼 실패 항목이 영영 비고 장중 누적 파일까지 지워졌다 -> 실패 항목만 재시도(성공분은 유지), 전부 성공하거나
     최대 시도에 도달해야 완료. 재시작 때도 err 가 남은 파일은 미완료로 보고 빈 항목만 이어 받는다. 누적 임시파일은 완료 후에만 삭제.
  3) 5분 표본 미룸(SLOW_SKIP_IF_LAT_OVER)은 단일 스레드 시절 장치 - 수집 스레드가 분리된 지금은 모의서버(lat≈8초)에서 5분 표본이 3분씩 늦어졌다 ->
     분리 스레드면 미루지 않는다(SLOW_DEFER_ONLY_IF_SHARED_THREAD=False 로 두면 종전 동작).
  4) 스필 파일(임시폴더)을 임시파일+os.replace 로 원자적으로 기록(쓰다 죽어 손상되는 것 방지). 손상된 스필은 .corrupt 로 옮기고 계속 진행하며,
     복구 확인은 성공했을 때만 '확인함'으로 표시(종전: 한 번 실패하면 영영 재시도 안 함).
  5) SIGTERM 수신 시 대기 중인 저장을 비우고 종료(종전 atexit 는 SIGTERM/kill 에서 실행되지 않았다). 저널 커밋은 락으로 직렬화(종료 flush 와 저장 스레드 동시 쓰기 방지).
  6) 5분 표본 첫 복원(.json 만 있는 날 저널 생성)을 저장 스레드로 넘김(_slow_cache_doc) - 디스크가 멈춘 날 slow 수집 스레드가 fsync 에 묶이지 않게.
     감시 스레드가 재기동할 때 kis.prune_sessions()로 죽은 스레드의 Session 정리(kis_client v2.5).
  ※ 채워진 표본(trend:ffill) 점검 결과: B8b/A10b 는 구간 변화량+forward-fill, S4 는 분 단위·변화 있는 분만 집계라 오신호 영향이 거의 없어 로직은 바꾸지 않았다.

[v5.31 - 2026-10-20 추가]  (⚠️ kis_client_v2.py v2.4 와 함께 사용 - v5.30 의 수집/저장 스레드 분리를 실제로 안전하게 만드는 보완)
  목적: ① 자료(표본) 저장 공백 제거  ② 표본 수집/저장/대시보드가 실매매를 밀지 않게 - v5.30 구조에서 남아 있던 원인을 수정
  1) [kis_client v2.4] 수집/하우스키핑 스레드가 KIS 클라이언트를 공유하는데 락이 전혀 없었다: GET Session 공유(한 스레드가 None 으로 리셋하는 순간 다른 스레드
     AttributeError -> 표본/주문 조회 실패), 토큰 동시 갱신(EGW00133), 호출량 합산으로 인한 초당 제한(EGW00201/429)과 그 5~20초 재시도 대기가 주문까지 지연.
     -> 스레드별 Session, 토큰 갱신 단일화, 전역 유량 게이트(주문/매매 스레드 우선), 초당 제한 재시도 대기 단축. 수집/하우스키핑 스레드는
        set_thread_priority("low")로 표시하고, housekeeping 이 토큰을 만료 전에 미리 갱신한다(주문 스레드가 갱신에 묶이지 않게).
  2) 저장 스레드 분리: 종전엔 journal-writer 1개가 [저널 append] + [하루치 스냅샷 .json 전체 fsync] + [전날 저널 gz 압축/검증(하루 첫 표본 = 09:00 개장 직후)]을 한 줄로 처리해,
     압축/스냅샷이 길면 저널 줄이 메모리 큐에만 쌓여 있었다. -> 저널 전용 스레드(journal-writer)와 스냅샷/정리 전용 스레드(snapshot-writer)로 분리.
  3) 저장 스레드 정지 감시: journal-writer 가 JW_STALL_SPILL_SEC 넘게 한 작업에 묶이면(예: /sdcard FUSE fsync 정지) 큐에 쌓인 저널 줄을 임시폴더 스필 파일로 즉시 내려
     그 사이 프로세스가 죽어도 재시작 때 복구한다(종전 스필은 "쓰기 실패" 때만 생겼다).
  4) 투자주체 조회 실패 시 표본 전체를 버리던 문제: 즉시 1회 재시도, 그래도 실패하면 직전 실측값(SIM_FILL_MAX_AGE_SEC 이내, 15:20 전)으로 채워 표본을 남긴다
     (filled="trend:ffill", err="trend" 표시). 종전엔 투자주체 한 번 실패로 idx/ETF 가격까지 그 분의 표본이 통째로 비었고 B8b/A10b/S4 판단 입력이 끊겼다.
  5) 원장 리셋 요청 폴링(HTTP, 최대 2초)을 housekeeping 스레드로 이동: 대시보드가 느리면 4초마다 매매 스레드가 2초씩 멈추던 문제. 실제 리셋 처리만 매매 스레드에서 수행.
  ※ 스위치: kis_client_v2.RATE_LIMIT_ENABLED=False 로 유량 게이트를 끌 수 있다. 나머지는 v5.30 스위치 그대로.

[v5.30 - 2026-10-20 추가]  (kis_client_v2.py / strategy_params.py 는 기존 버전 그대로 사용 가능)
  목적: ① 표본(1분/5분/분봉) 저장 실패·수집 지연으로 생기는 "자료 공백" 제거  ② 표본 수집/저장/대시보드가 실매매를 밀지 않게 분리
  원인(구조): 종전엔 메인 스레드 1개가 [매매 판단·주문] + [1분/5분 표본 수집(KIS 호출 십수 회)] + [표본 파일 저장(fsync)] +
    [대시보드 잔고/현재가/POST] + [수동요청 폴링]을 한 줄로 순차 실행했다. 그래서
      - 표본 수집이 느린 날(lat 7~15초, KIS 500 재시도) 그 시간만큼 B8b/A10b/S4/지수 전략 판단과 15:25 청산 시작이 밀렸고,
      - 체결 대기(wait_for_fill)·청산·대시보드 호출 중에는 반대로 1분 표본이 비었다(10-13 15:24~15:28 공백 등).
      - 외부 도구(Android /sdcard FUSE)에서 fsync 가 수백 ms~수 초 걸리면 그만큼 매매·표본이 함께 멈췄다.
  수정(모두 스위치로 끌 수 있음 - 끄면 v5.29 동작과 같다):
  1) 수집 전용 스레드(COLLECTOR_THREAD_ENABLED): 1분 표본은 "collector-fast", 5분 표본/지수·선물 분봉 누적/장 마감 후 분봉은
     "collector-slow" 스레드가 맡는다. 매매 스레드는 표본 수집을 기다리지 않고, 수집은 주문/체결 대기 중에도 멈추지 않는다
     (IDLE_HOOK 해제). 5분 표본이 길어져도 1분 표본이 늦어지지 않도록 두 스레드를 분리(COLLECTOR_SLOW_SEPARATE_THREAD).
  2) 메모리 우선 + 비동기 저장(JOURNAL_WRITER_ENABLED): 표본은 먼저 메모리(오늘 이력 캐시)에 반영해 B8b/A10b/S4/유사도가 바로 읽고,
     디스크(JSONL 저널 append+fsync, .json 스냅샷)는 "journal-writer" 스레드가 저장한다. 저장이 실패해도 표본은 메모리에 남고
     (대기 줄 최대 JOURNAL_PENDING_MAX, 종전 50줄은 길게 막히면 버려졌다) 5초마다 자동 재시도, 복구되면 순서대로 모두 기록한다.
     스냅샷(.json)은 밀리면 최신 1개로 합쳐 쓴다. 저널을 읽을 때 같은 시각(t)의 중복 줄(부분 기록 후 재시도 등)은 마지막 줄로 합친다.
     종료 시(atexit) 대기 중인 저장을 마저 비운다.
  3) 매 표본 디스크 재파싱 제거: _load_similarity_history() 가 오늘 이력을 메모리 캐시에서 돌려준다(종전: 호출마다 JSONL 전체 재읽기).
  4) 1분 표본 일정 보정: 드리프트 없는 분 간격(앵커)과 0.5초 폴링(종전 2초 폴링+시작시각 기준 60초라 표본마다 최대 2초씩 밀렸음),
     조회 실패 시 재시도 대기 10초→SIM_FAIL_RETRY_SEC(5초), 예외 쿨다운 20초→SIM_ERR_COOLDOWN_SEC(10초).
  5) 매매 루프 1초 주기(MAIN_TICK_SEC): 종전 20초 바깥 루프 + 2초 안쪽 루프. 15:25 전량청산을 15:25:00 직후 바로 시작하고(종전 최대 20초+표본시간
     지연), 미완료 시 FINAL_LIQ_RETRY_SEC(5초)마다 재시도(완료 후엔 종전 20초 주기). 한 단계가 느려도 다음 단계가 막히지 않게 단계별 예외 격리는 유지.
  6) 대시보드/하트비트/수동조회/최적화 폴링은 "housekeeping" 스레드(HOUSEKEEPING_THREAD_ENABLED)로 이동 - 잔고·현재가·POST 가 느려도 매매 틱이 안 밀린다.
     (원장 리셋 요청 처리는 원장을 바꾸므로 매매 스레드에 두고 4초 간격으로만 폴링)
  7) 스레드 감시(_bg_supervise): 수집/저장/하우스키핑 스레드가 죽으면 자동 재기동, 장중에 한 스레드가 BG_STALL_WARN_SEC 넘게 응답이 없으면 경고 알림.
  ※ kis 클라이언트(kis_client_v2)를 수집 스레드와 공유한다. 요청 자체는 독립이지만 토큰 갱신 등 내부 상태가 스레드 안전한지는
    kis_client_v2.py 에서 확인하세요. 문제가 의심되면 COLLECTOR_THREAD_ENABLED=False 로 두면 v5.29 와 같은 단일 스레드로 동작합니다.

[v5.29 - 2026-10-20 추가]  (strategy_params.py v1.3 / kis_client_v2.py v2.3과 함께 사용)
  오류 수정
  - 투자주체 매매동향(FHPTJ04030000) 조회가 실패하면 지수 기반 전략(지수반등/S5U)의 진입·청산 판단까지 통째로 멈추던 문제 수정
    (지수 전략은 투자주체 값을 쓰지 않는다. 손절/청산이 15:25 강제청산까지 밀릴 수 있었음).
    조회 실패 시에도 _index_only_fallback()이 지수만 조회해 지수반등/S5U를 같은 안전장치(자동매매 스위치/미확정 주문/원장 대조/손실한도)로 계속 처리한다.

[v5.28 - 2026-10-20 추가]  (strategy_params.py v1.3과 함께 사용)
  오류 수정
  - EXTRA_HOLIDAYS에 2026-07-17(제헌절, 2026년부터 공휴일/KRX 휴장) 누락분 추가
  - INDEX_EXTREMES_FROM_EXCHANGE 기본 True: 시뮬레이터(v1.3)와 실매매의 지수 시가/당일저점 정의를 일치시킴(낡은 주석 교정)
  - 종가청산 정산: 이전 청산 주문 기록이 없는데 계좌가 비어 있던 경우(수동 매도 등)는 마지막 가격으로 가짜 실현손익을 만들지 않고 손익 없이 정리
  - 원장 모드 불일치(같은 날 DRY_RUN↔실전 전환) 시 초기화 전에 원본 원장을 .modechg-타임스탬프로 백업

[v5.27 - 2026-10-20 추가]  (⚠️ kis_client_v2.py v2.3 / strategy_params.py v1.3과 함께 사용 - 구버전 kis_client_v2와도 기동은 되나 E4 효과는 없음)
  오류 수정
  - E1: logger를 대시보드 토큰 섹션보다 앞에서 정의(토큰 파일 손상 시 import 단계 NameError로 기동 실패하던 문제)
  - E2: 지수반등/S5U 자기 간격 타이머(price_last_ts)가 상태 복원에서 빠져 자기 간격 설정이 무시되던 문제
  - E3: S5U 시가/지수반등·S5U 당일 저점을 거래소 지수 응답의 시가/저가로 채우는 옵션 추가(INDEX_EXTREMES_FROM_EXCHANGE, 기본 OFF - 최적화 시뮬레이터 정의와 어긋나서). 청산 후 재무장한 S5U 저점은 유지
  - E4: 표시용/표본용 현재가 조회 retries=1(PRICE_QUERY_RETRIES) + 5분 표본 전체 예산(SLOW_SAMPLE_BUDGET_SEC=25초) - KIS 장애 시 단일 스레드가 수 분 멈추던 문제
  - 하트비트/대시보드 주기 갱신 예외 격리(잔고 조회 실패가 2초 루프 전체를 건너뛰게 하던 문제), 청산 미완료 점검 예외 격리
  - 종가청산 정산이 미확정 '매수'까지 지워 _unresolved_buy_exists(청산 완료 표시 보류)가 무력화되던 문제 - 매수 건은 남김
  - 다수결 수량가중이 유사도 게이트(allowed_keys)를 무시하던 문제(게이트 밖 주체까지 세어 ×300%)
  - 파라미터 하루 고정 시점을 08:50 이후 첫 조회로(PARAM_FREEZE_FROM_HHMM) - 자정 직후 고정돼 당일 아침 변경이 무시되던 문제
  - 대시보드 수동요청 폴러/푸시/원금 조회에 실패 쿨다운 적용, a10b_interval_min nan/inf 방어
  개선
  - idx200(KOSPI200 지수)은 get_futures_basis가 방금 조회한 값 재사용(get_index_price_recent, 20초 이내)

[v5.26 - 2026-10-19 추가]  (kis_client_v2.py v2.2 / strategy_params.py v1.1과 함께 사용)
  - 전략별 파라미터/시작시각을 하루 단위로 고정(첫 조회 시점 스냅샷, strategy_params_frozen.json에 저장해 재시작해도 유지):
    장중에 최적값 사용 스위치/수동값/대시보드 값이 바뀌어도 다음 거래일부터 반영(FREEZE_STRATEGY_PARAMS_INTRADAY=False면 즉시 반영)
  - 대시보드 수동 최적화 요청 폴링에 실패 백오프 적용(장중에도 5초마다 최대 2초씩 메인 루프를 막던 문제)
  - 수동 최적화: 이미 계산 중이라 False 가 돌아온 경우 '계산 실패'가 아니라 '이미 계산 중'으로 보고

[v5.25 - 2026-10-19 추가]  (kis_client_v2.py v2.2 그대로 사용)
  - 원장 저장: _save_strategy_ledger가 bool 반환 + 연속 실패 시 알림(재시작 시 옛 원장 복원으로 인한 중복 진입/잔량 오판 방지)
  - 원장 로드: 읽기/파싱 실패 시 원본을 .corrupt-타임스탬프로 백업 + 알림. strict=True 호출부(미확정 매수 확인/대조/청산 포기 점검)는 예외 전파
    (v5.24의 _unresolved_buy_exists 보수 처리는 _load_strategy_ledger가 예외를 삼켜 실제로는 동작하지 않았음 - 이번에 바로잡음)
  - _clamp_buy_qty: 종목별 현재가로 노출 계산(모르면 원장 평균단가로 추정+경고), 미확정 매수/접수 불명 매수/원장 밖 계좌 보유분 포함
  - _ledger_reconcile: 잔고 조회 실패 시 False(신규 매매 보류, 연속 실패 알림), 계좌>원장은 최초 1회 알림
  - 접수 불명(ambiguous) 주문은 "주문 실패/거부" 알림을 중복 발송하지 않음(B8b/A10b/S4 공용 _b8b_open, 개별/다수결 buy_own, sell_own 등)
  - _liquidation_giveup_check: 점검이 끝난 뒤에만 당일 완료 표시(예외 시 재시도), 미확정 매수/접수 불명 매수도 알림에 포함
  - strategy_start HH:MM 형식 검증(잘못된 값은 기본값으로 폴백, 1회 경고)
  - _ledger_sell: 원장 보유량 초과 매도분 경고 로그

[v5.24 - 2026-10-19 추가]  (kis_client_v2.py v2.2와 함께 사용)
  - 지수 분봉 장중 누적: retries=1 + 분 경계/개장 직후 회피(단일 스레드 루프 블로킹으로 1분 표본·전략 평가 표본이 비는 문제 방지)
  - _unresolved_buy_exists: 원장 로드 실패 시 True(보수적) - 종가청산 완료 표시 오판(오버나이트 보유) 방지
  - 접수 불명 매수 차단(_ambig_buys) 파일 저장/복원(재시작 후에도 유지), 주문내역 조회 계속 실패 시 10분마다 재알림
  - 메인 루프 예외 후 대기: 청산 구간(15:25~15:40)은 5초, 그 외 30초
  - sell_all 고아 주석 정리

[v5.23 - 2026-10-19 변경 요약]  (kis_client_v2.py v2.1과 함께 사용)
  - 선택 import 정리: get_futures_investor_split/get_program_trade_arb(kis_client에 없어 항상 None이던 죽은 폴백) 제거,
    나머지 선택 함수는 명시적 getattr로 로드, basis_signal import 실패 시에도 기동(대시보드 베이시스 상태만 비움)
  - 유사도 표본 함수 안의 지역변수 _sp(모듈 _sp=strategy_params와 이름 충돌 위험) → _fsp
  - _attach_fill_status: 재조회 실패 시 wait_for_fill이 남긴 마지막 체결 상태(부분체결)를 사용
  - 수동 최적화: 장중(OPTIMIZER_AFTER 이전) 요청은 거부(CPU 경합으로 주문/체결폴링 지연 방지). OPTIMIZER_MANUAL_BLOCK_MARKET_HOURS=False로 해제
  - 폐지된 오버나이트 잔재 제거: _sleep_until_match_time, get_market_open_match_time, sell_all(match_time=), MATCH_TIME_BUFFER_SEC 등
  - EXTRA_HOLIDAYS에 2027년 추가(우주항공청 2027 월력요항 기준 - KRX 12월 공지로 재확인할 것)
  - 지수 분봉: 장중 20분 주기 누적(_accumulate_index_bars) 후 장 마감 수집 때 병합(API 1회 반환량 한계 보완)
  - 분봉/최적화 시작 시각을 개장 순연일(수능일)만큼 뒤로 이동, 분봉 수집 시작 15:40→15:50(선물 마감 15:45)
  - 실전 + MAX_TOTAL_POSITION_KRW=0이면 기동 시 경고 로그(상한 금액은 자본에 따라 직접 설정)

⚠️ 과거 "SPX 게이트 오버나이트(08:40 매도 → 09:00 매수)" 전략은 2026-09-17에 폐지되어 이 파일에서 코드를 제거했습니다.
⚠️ Pydroid 3/Termux는 백그라운드에서 죽을 수 있으므로 화면을 켜두거나 wake-lock을 유지하세요.
⚠️ 처음에는 반드시 USE_VIRTUAL=True 또는 DRY_RUN=True 로 충분히 검증하세요.
⚠️ 공휴일 목록(EXTRA_HOLIDAYS)은 수동 관리입니다. 매년 12월에 다음 해 KRX 휴장일을 갱신하세요.
⚠️ 수능일처럼 개장이 순연되는 날은 SPECIAL_SCHEDULE_DAYS에 등록하면 장중 전략 시작/표본/B8b·A10b 첫 평가가 그만큼 뒤로 밀립니다.
"""
# 어느 폴더에서 실행해도 kis_client/notifier를 찾도록 경로 추가
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ⭐ 2026-10-24: 스크립트 폴더(.../Download/play)와 일별 저장 폴더(.../Download/play/day) 분리.
#   일별로 쌓이는 파일(intraday_similarity_history_*, intraday_slow_samples_*, intraday_minute_bars_*,
#   minute_bars_idx_acc_*, trade_exec_log_*)은 모두 DAY_DIR 에 저장/조회한다.
#   폴더를 또 옮기면 아래 한 줄(또는 환경변수 TRADING_DAY_DIR)만 고치면 된다.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DAY_DIR = os.environ.get("TRADING_DAY_DIR") or os.path.join(SCRIPT_DIR, "day")
try:
    os.makedirs(DAY_DIR, exist_ok=True)
except Exception as _e:
    print(f"[경고] 일별 저장 폴더 생성 실패({DAY_DIR}): {_e} - 스크립트 폴더로 대체")
    DAY_DIR = SCRIPT_DIR
import time
import threading
import re
import math
import json
import secrets
import logging
import logging.handlers
import traceback
import inspect
import queue
import copy
import atexit
from datetime import datetime, date, timedelta, timezone
from typing import Optional

# ⭐ v5.27(E1): _get_or_create_dashboard_token()이 import 시점에 호출되는데 그 안의 logger.warning()이
# logger 정의(아래 로깅 설정 섹션)보다 먼저 실행돼, 토큰 파일이 손상됐을 때 NameError로 기동 자체가 실패했다.
# getLogger("main")은 항상 같은 객체를 돌려주므로 여기서 먼저 만들어 둬도 아래 설정과 충돌하지 않는다.
logger = logging.getLogger("main")

import kis_client_v2 as _kcv2   # ⭐ 2026-10-14: wait_for_fill 중에도 1분 표본을 수집하는 유휴 훅 등록용
from kis_client_v2 import build_kis_client, get_balance, place_buy_order, \
                          place_sell_order, OrderAmbiguousError, \
                          wait_for_fill, get_current_price, get_investor_trend_market, get_index_price, \
                          get_orderable_qty
import requests

# ⭐ v5.27(E4): 표시용/표본용 현재가 조회는 재시도 1회(retries=1)로 제한한다. 종전 기본(retries=5)은 KIS 500/연결오류 시 1건에
# 50~80초가 걸려, 단일 스레드 루프(1분/5분 표본, 15:25 청산 직전 표시용 조회)가 수 분~십수 분 멈출 수 있었다.
PRICE_QUERY_RETRIES = 1
try:
    _PRICE_RETRIES_SUPPORTED = "retries" in inspect.signature(get_current_price).parameters
except (TypeError, ValueError):
    _PRICE_RETRIES_SUPPORTED = False


def _get_price_quick(kis, symbol: str):
    """현재가 조회를 retries=PRICE_QUERY_RETRIES로 호출한다(구버전 kis_client_v2는 retries 인자를 몰라 기본 동작)."""
    if _PRICE_RETRIES_SUPPORTED:
        return get_current_price(kis, symbol, retries=PRICE_QUERY_RETRIES)
    return get_current_price(kis, symbol)


# ⭐ 2026-10-18 신규: 전략별 개별 설정(시작시각/파라미터) + 과거자료 기반 최적값(장 종료 후 매일 재계산).
# strategy_params.py 가 없으면 종전과 완전히 같게 동작한다.
try:
    import strategy_params as _sp
except ImportError:
    _sp = None

# ⭐ 신규: 1분 표본에 함께 저장할 선물 투자자/비차익 프로그램/베이시스 조회(kis_client_v2.py).
# 구버전 kis_client_v2.py와 함께 쓰여도 죽지 않도록 import 실패 시 None으로 두고 해당 항목은 건너뛴다.
try:
    from kis_client_v2 import get_futures_investor_trend
except ImportError:
    get_futures_investor_trend = None
# ⭐ 2026-10-14 신규: 지수 시가/고저/전일종가(기존 응답에서 추출), 장 마감 후 분봉 OHLCV. 없으면 해당 기능만 건너뜀.
try:
    from kis_client_v2 import get_index_detail
except ImportError:
    get_index_detail = None
try:
    from kis_client_v2 import get_minute_bars_stock, get_minute_bars_index, get_minute_bars_futures
except ImportError:
    get_minute_bars_stock = get_minute_bars_index = get_minute_bars_futures = None
try:
    from kis_client_v2 import get_program_trade_nonarb
except ImportError:
    get_program_trade_nonarb = None
try:
    from kis_client_v2 import get_futures_basis
except ImportError:
    get_futures_basis = None
try:
    from kis_client_v2 import get_index_price_recent     # ⭐ v5.27: 직전 조회값 재사용(같은 사이클 중복 호출 제거)
except ImportError:
    get_index_price_recent = None
# ⭐ 2026-10-11 신규: ETF 매수1/매도1 호가·잔량, ETF iNAV(괴리율). kis_client_v2.py에 함수가 없으면
# None으로 두고 해당 필드는 저장만 건너뛴다(기존 수집은 그대로 동작).
#   get_etf_orderbook(kis, symbol) -> {"a1","b1","aq1","bq1"} (매도1가/매수1가/매도1잔량/매수1잔량)
#   get_etf_nav(kis, symbol)       -> {"nav","dprt"} (iNAV 또는 NAV 추정치, 괴리율 %)
try:
    from kis_client_v2 import get_etf_orderbook
except ImportError:
    get_etf_orderbook = None
try:
    from kis_client_v2 import get_etf_nav
except ImportError:
    get_etf_nav = None
try:
    from kis_client_v2 import get_futures_quote   # -> {"px","vol","oi"} 선물 현재가/누적거래량/미결제약정
except ImportError:
    get_futures_quote = None

# ⭐ 2026-10-14 신규(2~5번 보강): 아래 함수들은 kis_client_v2.py에 추가해야 동작한다. 없으면 해당 항목만 건너뛴다.
#   [1분 표본 - A계층]
#   get_futures_orderbook(kis)       -> {"a1","b1","aq1","bq1"} 미니선물 매도1/매수1 호가(pt)·잔량(계약)  (+1회)
#   get_program_trade_all(kis)       -> {"arb","nonarb"} 프로그램 순매수 차익/비차익을 한 번에(+0회, 기존 nonarb 호출 대체)
#   [5분 표본 - B계층]
#   get_market_breadth(kis, code)    -> {"up","down","flat","up_lmt","down_lmt"} 상승/하락/보합/상한/하한 종목수
#   get_vkospi(kis)                  -> VKOSPI 현재값(float)
#   get_putcall_volume_ratio(kis)    -> {"call_vol","put_vol"} (비율은 여기서 계산)
#   [5분 표본 - v5.22 패치] get_usdkrw(kis) -> USD/KRW 현재값(float) (+1회/5분)
# ⭐ v5.23: get_futures_investor_split / get_program_trade_arb 는 kis_client_v2.py에 없어 항상 None이던 죽은 폴백이라 제거했다
#   (선물 외국인/기관 매수·매도는 get_futures_investor_trend 응답, 차익/비차익은 get_program_trade_all 로 이미 수집된다).
#   아래는 구버전 kis_client_v2.py와 함께 써도 죽지 않도록 이름별로 없으면 None.
get_futures_orderbook = getattr(_kcv2, "get_futures_orderbook", None)
get_program_trade_all = getattr(_kcv2, "get_program_trade_all", None)
get_market_breadth = getattr(_kcv2, "get_market_breadth", None)
get_vkospi = getattr(_kcv2, "get_vkospi", None)
get_putcall_volume_ratio = getattr(_kcv2, "get_putcall_volume_ratio", None)
get_usdkrw = getattr(_kcv2, "get_usdkrw", None)

# ⭐ 2026-08-03: 이 파일 전체가 datetime.now()(시스템 로컬 타임존 의존)로 "오늘"/
# "지금 시각"을 구했는데, 실행 환경(Termux/안드로이드)이 KST가 아니라 UTC로 동작
# 중인 것으로 확인됐다(대시보드에 찍힌 체결/알림 시각이 실제 KST보다 정확히
# 9시간 늦게 나옴 - 09:08 KST 체결이 00:08로 표시됨). 매매 스케줄(08:40/09:00)이
# 하필 UTC 자정(=KST 09:00) 바로 옆이라, 이 오차가 단순 표시 문제를 넘어
# "날짜가 바뀌는 시점"까지 틀리게 만든다 - 예: 08:40 KST(=전날 23:40 UTC) 매도
# 기록과 09:08 KST(=당일 00:08 UTC) 매수 기록 "사이"에 서버 입장에서는 UTC
# 날짜가 넘어가버려, 대시보드가 "오늘 체결내역"을 초기화하며 매도 기록을
# 통째로 잃어버리는 사고로 이어졌다(simple_dashboard_server_v2.py의
# ensure_today() 참조). 시스템 타임존 설정에 기대지 않도록 KST(UTC+9, 서머타임
# 없음)를 코드에 직접 고정한다 - 아래 datetime.now(KST)로 통일.
KST = timezone(timedelta(hours=9))

# 베이시스 필터 신호 모듈 (장마감 후 자동 갱신 → 다음날 오버나이트 게이트로 사용)
try:
    import basis_signal
except ImportError:   # ⭐ v5.23: 대시보드 베이시스 상태 표시용일 뿐 - 없어도 매매는 기동한다
    basis_signal = None

# ============================================================
# 잔고 캐시 (짧은 TTL 내 중복 get_balance() 호출을 재사용 → API 폭주/500 에러 방지)
# ============================================================
BALANCE_CACHE_TTL_SEC = 15   # 이 시간 내 재호출은 캐시된 값을 재사용
_balance_cache = {"data": None, "ts": 0.0, "gen": 0}
_balance_cache_lock = threading.Lock()


def get_balance_cached(kis, force: bool = False):
    """
    get_balance()를 TTL 동안 캐싱해서 재사용.
    한 사이클(예: hc_cond_place 한 번 실행) 안에서 잔고조회가 여러 번 중복 호출되던 것을
    사실상 1회 호출로 줄여 KIS 서버 부하 및 500 에러 재발을 완화한다.
    force=True 이면 캐시를 무시하고 즉시 재조회(매도 직후 체결 확인 등 신선한 값이 꼭 필요할 때 사용).
    """
    now = time.time()
    with _balance_cache_lock:
        if not force and _balance_cache["data"] is not None and \
                (now - _balance_cache["ts"]) < BALANCE_CACHE_TTL_SEC:
            return _balance_cache["data"]
        gen = _balance_cache["gen"]

    balance = get_balance(kis)   # 실패 시 예외는 그대로 전파(캐시는 건드리지 않음)
    with _balance_cache_lock:
        # 조회 도중 invalidate가 호출됐다면(주문 제출/체결) 이 응답은 구버전일 수 있어 캐시에 저장하지 않는다.
        if _balance_cache["gen"] == gen:
            _balance_cache["data"] = balance
            _balance_cache["ts"] = time.time()
    return balance


def invalidate_balance_cache():
    """매수/매도 주문 등으로 잔고가 바뀔 만한 이벤트 후 캐시 무효화."""
    with _balance_cache_lock:
        _balance_cache["data"] = None
        _balance_cache["ts"] = 0.0
        _balance_cache["gen"] += 1


# ============================================================
# 대시보드 인증 토큰
# ============================================================
# ⭐ 2026-08-06 신규: 대시보드(simple_dashboard_server_v2.py)가 인증 없이
# 0.0.0.0(모든 네트워크 인터페이스)에 열려 있어서, 같은 공유기를 쓰는 다른
# 기기 누구나 계좌 잔고/보유종목/체결내역을 볼 수 있었다. 이 파일과 대시보드
# 서버가 로컬 파일 하나를 공유 비밀값으로 삼아 매 요청에 헤더로 실어 보내는
# 방식으로 최소한의 인증을 추가한다 - 어느 쪽이 먼저 실행되든 상관없다
# (동시 생성 경합 방지 방식은 아래 _get_or_create_dashboard_token() docstring 참조 -
# 최초엔 O_CREAT|O_EXCL만 썼다가, Termux 강제종료로 파일이 손상되는 사례를
# 감안해 임시파일+하드링크 방식으로 다시 다듬었다).
DASHBOARD_TOKEN_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "dashboard_token.json"
)


def _get_or_create_dashboard_token() -> str:
    """
    ⭐ 2026-08-06 수정: 기존엔 os.open(O_CREAT|O_EXCL)으로 파일에 직접 썼는데,
    안드로이드(Termux)는 배터리 최적화 등으로 프로세스가 예고 없이 죽는 일이
    흔해서(이 파일 곳곳의 termux-wake-lock 관련 주석 참조) json.dump() 도중
    죽으면 절반만 쓰인 손상된 dashboard_token.json이 남을 수 있었다. 그러면
    두 프로세스(이 파일과 대시보드 서버)가 그 손상 파일을 서로 다르게 읽거나
    파싱 실패로 각자 새 토큰을 메모리에서만 만들어버려 영영 어긋난다.

    이제 임시 파일에 통째로 쓰고 fsync한 뒤에만 최종 이름으로 옮긴다(중간에
    죽어도 dashboard_token.json은 "완전한 이전 상태" 아니면 "아예 없음" 둘 중
    하나만 가능). 가능하면 os.link()(대상이 이미 있으면 실패 - 동시 생성 경합도
    막아줌)를 쓰고, 이 프로젝트가 실제로 돌아가는 /sdcard 계열 안드로이드
    저장소는 하드링크를 지원하지 않는 경우가 있어 그때는 os.replace()(경합
    방지는 못 하지만 원자적 교체는 보장)로 대체한다. 또한 파일이 있는데 내용이
    손상돼 있으면(과거의 비원자적 쓰기가 남긴 잔재 등) 복구할 값이 없는 단순
    랜덤 문자열이므로 손상 파일은 지우고 새로 만든다.
    """
    def _try_load():
        try:
            with open(DASHBOARD_TOKEN_FILE, "r", encoding="utf-8") as f:
                t = json.load(f).get("token")
            return t or None
        except Exception:
            return None

    if os.path.exists(DASHBOARD_TOKEN_FILE):
        token = _try_load()
        if token:
            return token
        logger.warning("대시보드 토큰 파일이 손상되어 있음 - 삭제 후 새로 생성합니다")
        try:
            os.remove(DASHBOARD_TOKEN_FILE)
        except OSError as e:
            logger.warning(f"손상된 토큰 파일 삭제 실패({e}) - 그래도 재생성 시도")

    token = secrets.token_urlsafe(24)
    tmp_path = f"{DASHBOARD_TOKEN_FILE}.tmp.{os.getpid()}"
    try:
        fd = os.open(tmp_path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"token": token}, f)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp_path, DASHBOARD_TOKEN_FILE)
        except FileExistsError:
            # 그 사이 다른 프로세스(대시보드 서버 등)가 먼저 만들었음 - 그 값을 읽어서 맞춘다
            token = _try_load() or token
        except OSError:
            # 하드링크 미지원 파일시스템(예: 일부 안드로이드 /sdcard 마운트) - 대체 경로.
            # 동시생성 경합 방지는 못 하지만(극히 드물게 재시작 시 자연히 재수렴됨),
            # 부분쓰기로 인한 파일 손상은 이 경로로도 여전히 막아준다.
            os.replace(tmp_path, DASHBOARD_TOKEN_FILE)
    except Exception as e:
        logger.warning(f"대시보드 토큰 파일 생성 실패, 이번 실행에서만 쓰는 임시값 사용: {e}")
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
    return token


DASHBOARD_TOKEN = _get_or_create_dashboard_token()
_DASHBOARD_AUTH_HEADERS = {"X-Dashboard-Token": DASHBOARD_TOKEN}
# ⭐ 2026-09-21: 대시보드 주소를 한 곳으로 통합(포트/호스트 변경 시 여기 또는 환경변수 DASHBOARD_BASE_URL만 수정)
DASHBOARD_BASE_URL = os.environ.get("DASHBOARD_BASE_URL", "http://localhost:8000").rstrip("/")


# ============================================================
# 대시보드 업데이트
# ============================================================
DASHBOARD_URL = DASHBOARD_BASE_URL + "/api/update"
DASHBOARD_PRINCIPAL_URL = DASHBOARD_BASE_URL + "/api/principal"
PRINCIPAL_FALLBACK = 500_000  # ⭐ 대시보드 원금 조회 실패 시에만 쓰는 최후 보루값

# ⭐ 2026-08-06: 대시보드가 오래 다운된 채로 이 프로세스가 재시작되면 위
# PRINCIPAL_FALLBACK(기본값)으로 곧장 떨어져 실제 원금과 동떨어진 손익률이
# 표시될 수 있었다. 마지막으로 성공한 원금 값을 로컬 파일에도 남겨서, 재시작
# 직후 대시보드가 아직 안 떴을 때는 이 캐시를 기본값보다 먼저 사용한다.
PRINCIPAL_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "principal_local_cache.json"
)

# ⭐ 2026-07 재개정: 원금은 더 이상 이 파일에 하드코딩하지 않는다. 대시보드
# (simple_dashboard_server_v2.py, principal.json에 영속화)가 원금의 단일 진실
# 소스(source of truth)이고, 여기서는 매번 GET /api/principal로 읽어와서
# pnl/return_pct 계산에 쓴다. 사람이 대시보드 화면에서 "원금 저장" 버튼으로
# 바꾸면 다음 update_dashboard() 호출부터 바로 반영된다.
_principal_cache = {"value": None, "ts": 0.0}
PRINCIPAL_CACHE_TTL_SEC = 30  # 매 호출마다 API 왕복하지 않도록 짧게 캐싱


def _load_principal_local_cache() -> float:
    """재시작 직후(메모리 캐시가 비어있을 때) 쓰는 로컬 파일 폴백. 실패 시 None."""
    try:
        if os.path.exists(PRINCIPAL_LOCAL_CACHE_FILE):
            with open(PRINCIPAL_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = float(json.load(f).get("principal"))
            if v > 0:
                return v
    except Exception as e:
        logger.debug(f"원금 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_principal_local_cache(principal: float) -> None:
    try:
        _atomic_write_json(PRINCIPAL_LOCAL_CACHE_FILE, {"principal": principal}, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"원금 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_principal(force: bool = False) -> float:
    """
    대시보드에 저장된 원금을 조회. TTL(PRINCIPAL_CACHE_TTL_SEC) 동안 캐싱해서
    재사용한다. 조회 실패(대시보드 미기동 등) 시에는 ①캐시된 마지막 값
    → ②로컬 파일에 남겨둔 마지막 성공값(재시작으로 ①이 비어있는 경우 대비,
    2026-08-06 추가) → ③PRINCIPAL_FALLBACK 순으로 대체한다 - 원금 조회 실패로
    대시보드 갱신 자체가 죽는 일은 없어야 하므로 예외를 던지지 않는다.
    """
    now = time.time()
    if not force and _principal_cache["value"] is not None \
            and (now - _principal_cache["ts"]) < PRINCIPAL_CACHE_TTL_SEC:
        return _principal_cache["value"]

    if not force and _dashboard_recently_failed("principal"):   # ⭐ v5.27: 직전 조회 실패 직후엔 재조회 없이 폴백(조용히)
        if _principal_cache["value"] is not None:
            return _principal_cache["value"]
        _lc = _load_principal_local_cache()
        return _lc if _lc is not None else PRINCIPAL_FALLBACK

    try:
        resp = requests.get(DASHBOARD_PRINCIPAL_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        _pj = resp.json()
        if not isinstance(_pj, dict) or _pj.get("principal") is None:
            raise ValueError("원금 키 누락(폴백값을 캐시에 저장하지 않음)")
        principal = float(_pj["principal"])
        if principal <= 0:
            raise ValueError(f"원금 값이 비정상({principal})")
        _principal_cache["value"] = principal
        _principal_cache["ts"] = now
        _save_principal_local_cache(principal)
        return principal
    except Exception as e:
        _mark_dashboard_failed("principal")
        if _principal_cache["value"] is not None:
            logger.warning(f"원금 조회 실패 - 캐시된 값({_principal_cache['value']}원) 재사용: {e}")
            return _principal_cache["value"]
        local_cached = _load_principal_local_cache()
        if local_cached is not None:
            logger.warning(f"원금 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}원) 사용: {e}")
            _principal_cache["value"] = local_cached
            _principal_cache["ts"] = now
            return local_cached
        logger.warning(f"원금 조회 실패, 캐시도 없음 - 기본값({PRINCIPAL_FALLBACK}원) 사용: {e}")
        return PRINCIPAL_FALLBACK


# ============================================================
# 거래 방식(현금/신용) - 대시보드에서 설정, get_principal()과 동일한 패턴
# ============================================================
# ⭐ 2026-08-19 신규. 이 함수는 "사용자가 대시보드에서 뭘 선택했는지"를 알려준다.
# 실제 신용 매수 주문은 kis_client_v2.py의 place_credit_buy_order()(한국투자증권
# 공식 API 문서 "주식주문(신용)" 시트 기준, TR_ID=TTTC0052U, CRDT_TYPE=21 등)가
# 처리하고, 아래 overnight_morning_exit() [2]단계가 get_trade_mode()의 값에 따라
# place_buy_order/place_credit_buy_order 중 하나를 호출한다. 단, 모의투자
# 계좌(kis.use_virtual=True)는 신용주문 TR_ID 자체가 없어서(KIS 공식 정책) 그
# 조합일 때만 현금거래로 안전하게 대체한다 - 그 외에는 신용 선택 시 실제로
# 신용주문이 나간다.
DASHBOARD_TRADE_MODE_URL = DASHBOARD_BASE_URL + "/api/trade_mode"
TRADE_MODE_FALLBACK = "cash"  # 조회 실패 시 항상 안전한 쪽(현금)으로 폴백
TRADE_MODE_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "trade_mode_local_cache.json"
)
_trade_mode_cache = {"value": None, "ts": 0.0}
TRADE_MODE_CACHE_TTL_SEC = 30  # get_principal()과 동일한 TTL


def _load_trade_mode_local_cache() -> str:
    try:
        if os.path.exists(TRADE_MODE_LOCAL_CACHE_FILE):
            with open(TRADE_MODE_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f).get("trade_mode")
            if v in ("cash", "credit"):
                return v
    except Exception as e:
        logger.debug(f"거래방식 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_trade_mode_local_cache(mode: str) -> None:
    try:
        _atomic_write_json(TRADE_MODE_LOCAL_CACHE_FILE, {"trade_mode": mode}, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"거래방식 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_trade_mode(force: bool = False) -> str:
    """
    대시보드에 저장된 거래 방식("cash" 또는 "credit")을 조회. get_principal()과
    완전히 동일한 폴백 구조(①TTL 캐시 →②마지막 메모리 캐시 →③로컬 파일 캐시
    →④TRADE_MODE_FALLBACK="cash"). 조회 실패 시에도 예외를 던지지 않고, 항상
    안전한 기본값(현금)으로 수렴한다.
    """
    now = time.time()
    if not force and _trade_mode_cache["value"] is not None \
            and (now - _trade_mode_cache["ts"]) < TRADE_MODE_CACHE_TTL_SEC:
        return _trade_mode_cache["value"]

    if not force and _dashboard_recently_failed("trade_mode"):
        if _trade_mode_cache["value"] is not None:
            return _trade_mode_cache["value"]
        _lm = _load_trade_mode_local_cache()
        return _lm if _lm is not None else TRADE_MODE_FALLBACK

    try:
        resp = requests.get(DASHBOARD_TRADE_MODE_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        mode = resp.json().get("trade_mode", TRADE_MODE_FALLBACK)
        if mode not in ("cash", "credit"):
            raise ValueError(f"거래방식 값이 비정상({mode!r})")
        _trade_mode_cache["value"] = mode
        _trade_mode_cache["ts"] = now
        _save_trade_mode_local_cache(mode)
        return mode
    except Exception as e:
        _mark_dashboard_failed("trade_mode")
        if _trade_mode_cache["value"] is not None:
            logger.warning(f"거래방식 조회 실패 - 캐시된 값({_trade_mode_cache['value']}) 재사용: {e}")
            return _trade_mode_cache["value"]
        local_cached = _load_trade_mode_local_cache()
        if local_cached is not None:
            logger.warning(f"거래방식 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}) 사용: {e}")
            _trade_mode_cache["value"] = local_cached
            _trade_mode_cache["ts"] = now
            return local_cached
        logger.warning(f"거래방식 조회 실패, 캐시도 없음 - 기본값({TRADE_MODE_FALLBACK}) 사용: {e}")
        return TRADE_MODE_FALLBACK


# ============================================================
# 자동매매 시작/중지 - 대시보드에서 설정, get_trade_mode()와 동일한 패턴
# ============================================================
# ⭐ 2026-09-17 신규: 대시보드의 "▶ 시작 / ⏸ 중지" 버튼으로 신규 매매 신호
# 처리(intraday_trend_check_and_trade)를 껐다 켰다 할 수 있다. 단, 당일
# 종가전 강제청산(intraday_final_liquidation)은 이 스위치와 무관하게 항상
# 실행된다 - "중지"를 인버스/KODEX200을 오버나이트로 들고 있어도 된다는
# 뜻으로 오해하면 위험하므로, 포지션 정리는 안전을 위해 별도로 취급한다.
DASHBOARD_TRADING_ENABLED_URL = DASHBOARD_BASE_URL + "/api/trading_enabled"
# ⭐ 조회 실패 시 폴백값을 True(=매매 계속)로 둔다 - trade_mode의 "실패 시
# 안전한 현금거래로" 원칙과 달리, 여기서는 "대시보드가 잠깐 응답 안 한다고
# 매매가 갑자기 전부 멈추는" 쪽이 더 위험할 수 있다(예: 이미 보유 중인
# 포지션의 반대신호 청산이 계속 막힐 수 있음). 사용자가 명시적으로 중지를
# 눌렀다면 그 값은 아래 메모리/파일 캐시에 남아있으므로, 대시보드가 완전히
# 처음부터(캐시 없이) 응답 불가일 때만 이 폴백이 쓰인다.
TRADING_ENABLED_FALLBACK = os.environ.get("TRADING_ENABLED_FALLBACK", "1") != "0"   # 환경변수 TRADING_ENABLED_FALLBACK=0 이면 캐시 없는 최초 실패 시 매매 중지(fail-closed)
TRADING_ENABLED_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "trading_enabled_local_cache.json"
)
_trading_enabled_cache = {"value": None, "ts": 0.0}
TRADING_ENABLED_CACHE_TTL_SEC = 15  # 시작/중지는 반응성이 중요하므로 다른 설정(30초)보다 짧게


def _load_trading_enabled_local_cache() -> Optional[bool]:
    try:
        if os.path.exists(TRADING_ENABLED_LOCAL_CACHE_FILE):
            with open(TRADING_ENABLED_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f).get("trading_enabled")
            if isinstance(v, bool):
                return v
    except Exception as e:
        logger.debug(f"자동매매 시작/중지 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_trading_enabled_local_cache(enabled: bool) -> None:
    try:
        _atomic_write_json(TRADING_ENABLED_LOCAL_CACHE_FILE, {"trading_enabled": enabled}, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"자동매매 시작/중지 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_trading_enabled(force: bool = False) -> bool:
    """
    대시보드에서 설정한 자동매매 시작/중지 상태를 조회한다. get_trade_mode()와
    동일한 폴백 구조(①TTL 캐시 →②마지막 메모리 캐시 →③로컬 파일 캐시
    →④TRADING_ENABLED_FALLBACK=True)이며, 조회 실패 시에도 예외를 던지지 않는다.
    """
    now = time.time()
    if not force and _trading_enabled_cache["value"] is not None \
            and (now - _trading_enabled_cache["ts"]) < TRADING_ENABLED_CACHE_TTL_SEC:
        return _trading_enabled_cache["value"]

    if not force and _dashboard_recently_failed("trading_enabled"):
        if _trading_enabled_cache["value"] is not None:
            return _trading_enabled_cache["value"]
        _lc = _load_trading_enabled_local_cache()
        return _lc if _lc is not None else TRADING_ENABLED_FALLBACK

    try:
        resp = requests.get(DASHBOARD_TRADING_ENABLED_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        enabled = resp.json().get("trading_enabled")
        if not isinstance(enabled, bool):
            raise ValueError(f"자동매매 시작/중지 값이 비정상({enabled!r})")
        _trading_enabled_cache["value"] = enabled
        _trading_enabled_cache["ts"] = now
        _save_trading_enabled_local_cache(enabled)
        return enabled
    except Exception as e:
        _mark_dashboard_failed("trading_enabled")
        if _trading_enabled_cache["value"] is not None:
            logger.warning(f"자동매매 시작/중지 조회 실패 - 캐시된 값({_trading_enabled_cache['value']}) 재사용: {e}")
            return _trading_enabled_cache["value"]
        local_cached = _load_trading_enabled_local_cache()
        if local_cached is not None:
            logger.warning(f"자동매매 시작/중지 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}) 사용: {e}")
            _trading_enabled_cache["value"] = local_cached
            _trading_enabled_cache["ts"] = now
            return local_cached
        logger.warning(f"자동매매 시작/중지 조회 실패, 캐시도 없음 - 기본값({TRADING_ENABLED_FALLBACK}) 사용: {e}")
        return TRADING_ENABLED_FALLBACK


# ============================================================
# 매매간격(초) - 대시보드에서 설정, get_trade_qty()와 동일한 패턴
#
# ⭐ 2026-09-19: 목표시각(INTRADAY_CHECK_TIMES) 폴링을 삭제하고 다시 이 함수
# (get_check_interval())를 intraday_trend_check_and_trade()가 호출한다.
# 대시보드에서 매매간격을 바꾸면 최대 CHECK_INTERVAL_CACHE_TTL_SEC(30초) 안에
# 실제 체크/매매 주기에 반영된다.
# ⭐ 2026-09-17 신규: 개인매매동향 체크/매매 간격을 대시보드에서 바꿀 수 있게
# 옮겼다. 기존엔 아래 INTRADAY_CHECK_INTERVAL_SEC(300초)로 하드코딩돼 있었는데,
# 이 상수는 이제 "기본값이자 최후 폴백"일 뿐이다.
DASHBOARD_CHECK_INTERVAL_URL = DASHBOARD_BASE_URL + "/api/check_interval"
CHECK_INTERVAL_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "check_interval_local_cache.json"
)
_check_interval_cache = {"value": None, "ts": 0.0}
CHECK_INTERVAL_CACHE_TTL_SEC = 30  # get_trade_qty()와 동일한 TTL

# ⭐ 개선: 대시보드가 짧게 재시작/단절되는 동안, 이 아래 get_check_interval() /
# get_similarity_period() / get_strategy_settings()처럼 2초 간격 루프에서 반복 호출되는
# 함수들이 매번 새로 네트워크를 재시도하며 동일한 경고 로그를 쏟아내는 것을 막기 위한
# 공용 "실패 쿨다운". 실패 시 키별로 지금 시각을 기록해두고, 쿨다운(10초) 안에는
# 재시도/재로깅 없이 곧장 폴백값을 조용히 반환한다. 쿨다운이 지나면 다시 정상 시도한다.
_DASHBOARD_FAIL_COOLDOWN_SEC = 10
_dashboard_fail_ts: dict = {}


def _dashboard_recently_failed(key: str) -> bool:
    return time.time() - _dashboard_fail_ts.get(key, 0.0) < _DASHBOARD_FAIL_COOLDOWN_SEC


def _mark_dashboard_failed(key: str) -> None:
    _dashboard_fail_ts[key] = time.time()


def _load_check_interval_local_cache() -> Optional[int]:
    try:
        if os.path.exists(CHECK_INTERVAL_LOCAL_CACHE_FILE):
            with open(CHECK_INTERVAL_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f).get("check_interval_sec")
            if v and int(v) > 0:
                return int(v)
    except Exception as e:
        logger.debug(f"매매간격 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_check_interval_local_cache(interval_sec: int) -> None:
    try:
        _atomic_write_json(CHECK_INTERVAL_LOCAL_CACHE_FILE, {"check_interval_sec": interval_sec}, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"매매간격 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_check_interval(force: bool = False) -> int:
    """
    대시보드에서 설정한 개인매매동향 체크/매매 간격(초)을 조회한다. get_trade_qty()와
    동일한 폴백 구조(①TTL 캐시 →②마지막 메모리 캐시 →③로컬 파일 캐시 →
    ④INTRADAY_CHECK_INTERVAL_SEC 하드코딩 기본값). 조회 실패 시에도 예외를
    던지지 않아서, 이 값 하나 때문에 장중 체크 루프 자체가 죽지 않는다.
    """
    now = time.time()
    if not force and _check_interval_cache["value"] is not None \
            and (now - _check_interval_cache["ts"]) < CHECK_INTERVAL_CACHE_TTL_SEC:
        return _check_interval_cache["value"]

    if not force and _dashboard_recently_failed("check_interval"):
        return (_check_interval_cache["value"]
                or _load_check_interval_local_cache()
                or INTRADAY_CHECK_INTERVAL_SEC)

    try:
        resp = requests.get(DASHBOARD_CHECK_INTERVAL_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        interval_sec = int(resp.json().get("check_interval_sec", 0))
        if interval_sec <= 0:
            raise ValueError(f"매매간격 값이 비정상({interval_sec})")
        _check_interval_cache["value"] = interval_sec
        _check_interval_cache["ts"] = now
        _save_check_interval_local_cache(interval_sec)
        return interval_sec
    except Exception as e:
        _mark_dashboard_failed("check_interval")
        if _check_interval_cache["value"] is not None:
            logger.warning(f"매매간격 조회 실패 - 캐시된 값({_check_interval_cache['value']}초) 재사용: {e}")
            return _check_interval_cache["value"]
        local_cached = _load_check_interval_local_cache()
        if local_cached is not None:
            logger.warning(f"매매간격 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}초) 사용: {e}")
            _check_interval_cache["value"] = local_cached
            _check_interval_cache["ts"] = now
            return local_cached
        logger.warning(f"매매간격 조회 실패, 캐시도 없음 - 기본값({INTRADAY_CHECK_INTERVAL_SEC}초) 사용: {e}")
        return INTRADAY_CHECK_INTERVAL_SEC


# ============================================================
# 매매 시작시간(HH:MM) - 대시보드에서 설정, get_check_interval()과 동일한 패턴
#
# ⭐ 2026-09-26 신규: 개인매매동향 장중 전략(intraday_trend_check_and_trade)이 신규
# 신호매매를 시작하는 시각. 기존엔 INTRADAY_START_TIME(09:30)으로 코드에 고정돼
# 있었는데, 대시보드에서 바꿀 수 있게 옮겼다 - INTRADAY_START_TIME은 이제
# "기본값이자 최후 폴백"일 뿐이다. INTRADAY_END_TIME(신규 신호매매 종료)과
# INTRADAY_FINAL_SELL_TIME(전량청산)은 이번 변경 대상이 아니다(그대로 고정).
DASHBOARD_INTRADAY_START_TIME_URL = DASHBOARD_BASE_URL + "/api/intraday_start_time"
INTRADAY_START_TIME_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "intraday_start_time_local_cache.json"
)
_intraday_start_time_cache = {"value": None, "ts": 0.0}
INTRADAY_START_TIME_CACHE_TTL_SEC = 30  # get_check_interval()과 동일한 TTL


def _load_intraday_start_time_local_cache() -> Optional[str]:
    try:
        if os.path.exists(INTRADAY_START_TIME_LOCAL_CACHE_FILE):
            with open(INTRADAY_START_TIME_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f).get("intraday_start_time")
            if v and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
                return v
    except Exception as e:
        logger.debug(f"매매 시작시간 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_intraday_start_time_local_cache(start_time: str) -> None:
    try:
        _atomic_write_json(INTRADAY_START_TIME_LOCAL_CACHE_FILE, {"intraday_start_time": start_time}, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"매매 시작시간 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_intraday_start_time(force: bool = False) -> str:
    """
    대시보드에서 설정한 개인매매동향 장중 전략 시작시각(HH:MM)을 조회한다.
    get_check_interval()과 동일한 폴백 구조(①TTL 캐시 →②마지막 메모리 캐시 →
    ③로컬 파일 캐시 →④INTRADAY_START_TIME 하드코딩 기본값). 조회 실패 시에도
    예외를 던지지 않아서, 이 값 하나 때문에 장중 체크 루프 자체가 죽지 않는다.
    """
    now = time.time()
    if not force and _intraday_start_time_cache["value"] is not None \
            and (now - _intraday_start_time_cache["ts"]) < INTRADAY_START_TIME_CACHE_TTL_SEC:
        return _intraday_start_time_cache["value"]

    if not force and _dashboard_recently_failed("intraday_start_time"):
        return (_intraday_start_time_cache["value"]
                or _load_intraday_start_time_local_cache()
                or INTRADAY_START_TIME)

    try:
        resp = requests.get(DASHBOARD_INTRADAY_START_TIME_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        start_time = str(resp.json().get("intraday_start_time", ""))
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", start_time):
            raise ValueError(f"매매 시작시간 값이 비정상({start_time})")
        _intraday_start_time_cache["value"] = start_time
        _intraday_start_time_cache["ts"] = now
        _save_intraday_start_time_local_cache(start_time)
        return start_time
    except Exception as e:
        _mark_dashboard_failed("intraday_start_time")
        if _intraday_start_time_cache["value"] is not None:
            logger.warning(f"매매 시작시간 조회 실패 - 캐시된 값({_intraday_start_time_cache['value']}) 재사용: {e}")
            return _intraday_start_time_cache["value"]
        local_cached = _load_intraday_start_time_local_cache()
        if local_cached is not None:
            logger.warning(f"매매 시작시간 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}) 사용: {e}")
            _intraday_start_time_cache["value"] = local_cached
            _intraday_start_time_cache["ts"] = now
            return local_cached
        logger.warning(f"매매 시작시간 조회 실패, 캐시도 없음 - 기본값({INTRADAY_START_TIME}) 사용: {e}")
        return INTRADAY_START_TIME


# ============================================================
# ⭐ 2026-09-23 신규: 유사도(지수 vs 개인/외국인/기관 방향 일치율) 측정
#
# 표본 수집 간격은 대시보드 매매간격(get_check_interval())과 완전히 분리된 고정값이다 -
# 매매간격을 얼마로 잡든(짧게 잡아 자주 매매하든, 길게 잡아 드물게 매매하든) 유사도용
# 지수/투자주체 데이터는 항상 이 간격으로 별도 조회해서 쌓는다. 대시보드 설정
# 대상이 아니다(사용자 요청: "매매간격과 별도로 유사도 계산은 고정 간격으로").
# ⭐ 2026-09-23 변경: 3분 → 1분(사용자 요청, 백테스트용 표본을 더 촘촘히 쌓기 위함).
SIMILARITY_SAMPLE_INTERVAL_SEC = 60
_last_similarity_sample_ts = 0.0

# ⭐ 2026-09-23 신규: 유사도 표본 수집 구간의 종료 시각. 실제 매매 신규 신호 컷오프인
# INTRADAY_END_TIME(15:20)과는 별개로, 사용자 요청에 따라 09:00~15:30까지 수집한다
# (장 마감 동시호가 직전까지 데이터를 더 확보하기 위함 - 매매 로직에는 영향 없음).
SIMILARITY_WINDOW_END_TIME = "15:30"

# "어느 구간의 표본을 유사도 계산에 쓸지"는 대시보드에서 설정한다(위 간격 자체와는 별개).
DASHBOARD_SIMILARITY_PERIOD_URL = DASHBOARD_BASE_URL + "/api/similarity_period"
SIMILARITY_PERIOD_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "similarity_period_local_cache.json"
)
_similarity_period_cache = {"value": None, "ts": 0.0}
SIMILARITY_PERIOD_CACHE_TTL_SEC = 30  # get_check_interval()과 동일한 TTL
SIMILARITY_PERIOD_FALLBACK = {"mode": "full", "start": "09:00", "end": "15:30"}  # SIMILARITY_WINDOW_END_TIME과 동일값(정의 순서상 리터럴 사용)


# ⭐ 2026-09-23 신규: 기간2(화면 비교/모니터링 전용) - 실제 매매("유사도 최고 자동")는
# 계속 기간1(get_similarity_period())만 기준으로 삼는다. 기간2는 항상 "최근 N분"만
# 있고(전체 모드 없음) enabled로 켜고 끈다. get_check_interval()과 동일한 폴백 구조.
DASHBOARD_SIMILARITY_PERIOD2_URL = DASHBOARD_BASE_URL + "/api/similarity_period2"
SIMILARITY_PERIOD2_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "similarity_period2_local_cache.json"
)
_similarity_period2_cache = {"value": None, "ts": 0.0}
SIMILARITY_PERIOD2_FALLBACK = {"enabled": False, "minutes": 10}


def _valid_similarity_period2_local(period) -> bool:
    if not isinstance(period, dict):
        return False
    minutes = period.get("minutes")
    return isinstance(period.get("enabled"), bool) and isinstance(minutes, (int, float)) and minutes > 0


def _load_similarity_period2_local_cache() -> Optional[dict]:
    try:
        if os.path.exists(SIMILARITY_PERIOD2_LOCAL_CACHE_FILE):
            with open(SIMILARITY_PERIOD2_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f)
            if _valid_similarity_period2_local(v):
                return v
    except Exception as e:
        logger.debug(f"유사도 측정 기간2 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_similarity_period2_local_cache(period: dict) -> None:
    try:
        _atomic_write_json(SIMILARITY_PERIOD2_LOCAL_CACHE_FILE, period, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"유사도 측정 기간2 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_similarity_period2(force: bool = False) -> dict:
    """대시보드에서 설정한 기간2(화면 비교용)를 조회한다. get_similarity_period()와
    동일한 폴백 구조. 값을 못 읽으면 사용 안 함(enabled=False)으로 폴백한다 -
    화면 표시 전용이라 실패해도 매매에는 전혀 영향이 없다."""
    now = time.time()
    if not force and _similarity_period2_cache["value"] is not None \
            and (now - _similarity_period2_cache["ts"]) < SIMILARITY_PERIOD_CACHE_TTL_SEC:
        return _similarity_period2_cache["value"]

    if not force and _dashboard_recently_failed("similarity_period2"):
        return (_similarity_period2_cache["value"]
                or _load_similarity_period2_local_cache()
                or SIMILARITY_PERIOD2_FALLBACK)

    try:
        resp = requests.get(DASHBOARD_SIMILARITY_PERIOD2_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        period = resp.json()
        if not _valid_similarity_period2_local(period):
            raise ValueError(f"유사도 측정 기간2 값이 비정상({period})")
        _similarity_period2_cache["value"] = period
        _similarity_period2_cache["ts"] = now
        _save_similarity_period2_local_cache(period)
        return period
    except Exception as e:
        _mark_dashboard_failed("similarity_period2")
        if _similarity_period2_cache["value"] is not None:
            logger.warning(f"유사도 측정 기간2 조회 실패 - 캐시된 값({_similarity_period2_cache['value']}) 재사용: {e}")
            return _similarity_period2_cache["value"]
        local_cached = _load_similarity_period2_local_cache()
        if local_cached is not None:
            logger.warning(f"유사도 측정 기간2 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}) 사용: {e}")
            _similarity_period2_cache["value"] = local_cached
            _similarity_period2_cache["ts"] = now
            return local_cached
        logger.warning(f"유사도 측정 기간2 조회 실패, 캐시도 없음 - 기본값({SIMILARITY_PERIOD2_FALLBACK}) 사용: {e}")
        return SIMILARITY_PERIOD2_FALLBACK


def _valid_similarity_period_local(period) -> bool:
    if not isinstance(period, dict):
        return False
    mode = period.get("mode")
    if mode == "custom":
        # ⭐ 2026-09-23 변경: "기간 지정"을 시작/종료 시각 지정 → "최근 N분(rolling)"으로 변경.
        # 예: minutes=60이면 "지금으로부터 60분 전 ~ 지금"까지의 표본만 사용.
        minutes = period.get("minutes")
        return isinstance(minutes, (int, float)) and minutes > 0
    return (mode == "full"
            and isinstance(period.get("start"), str) and isinstance(period.get("end"), str))


def _load_similarity_period_local_cache() -> Optional[dict]:
    try:
        if os.path.exists(SIMILARITY_PERIOD_LOCAL_CACHE_FILE):
            with open(SIMILARITY_PERIOD_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                v = json.load(f)
            if _valid_similarity_period_local(v):
                return v
    except Exception as e:
        logger.debug(f"유사도 측정 기간 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _save_similarity_period_local_cache(period: dict) -> None:
    try:
        _atomic_write_json(SIMILARITY_PERIOD_LOCAL_CACHE_FILE, period, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"유사도 측정 기간 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_similarity_period(force: bool = False) -> dict:
    """
    대시보드에서 설정한 유사도 측정 기간을 조회한다. get_check_interval()과 동일한
    폴백 구조(①TTL 캐시 →②마지막 메모리 캐시 →③로컬 파일 캐시 →④하드코딩 기본값).
    mode="full"이면 09:00부터 지금까지 쌓인 표본을 전부 쓰고, mode="custom"이면
    start~end 구간의 표본만 쓴다(그 구간 밖에서는 표본 수집도 건너뜀).
    """
    now = time.time()
    if not force and _similarity_period_cache["value"] is not None \
            and (now - _similarity_period_cache["ts"]) < SIMILARITY_PERIOD_CACHE_TTL_SEC:
        return _similarity_period_cache["value"]

    if not force and _dashboard_recently_failed("similarity_period"):
        return (_similarity_period_cache["value"]
                or _load_similarity_period_local_cache()
                or SIMILARITY_PERIOD_FALLBACK)

    try:
        resp = requests.get(DASHBOARD_SIMILARITY_PERIOD_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        period = resp.json()
        if not _valid_similarity_period_local(period):
            raise ValueError(f"유사도 측정 기간 값이 비정상({period})")
        _similarity_period_cache["value"] = period
        _similarity_period_cache["ts"] = now
        _save_similarity_period_local_cache(period)
        return period
    except Exception as e:
        _mark_dashboard_failed("similarity_period")
        if _similarity_period_cache["value"] is not None:
            logger.warning(f"유사도 측정 기간 조회 실패 - 캐시된 값({_similarity_period_cache['value']}) 재사용: {e}")
            return _similarity_period_cache["value"]
        local_cached = _load_similarity_period_local_cache()
        if local_cached is not None:
            logger.warning(f"유사도 측정 기간 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}) 사용: {e}")
            _similarity_period_cache["value"] = local_cached
            _similarity_period_cache["ts"] = now
            return local_cached
        logger.warning(f"유사도 측정 기간 조회 실패, 캐시도 없음 - 기본값({SIMILARITY_PERIOD_FALLBACK}) 사용: {e}")
        return SIMILARITY_PERIOD_FALLBACK


def _in_similarity_window(now_str: str, period: dict) -> bool:
    """now_str("HH:MM")이 유사도 표본 수집 구간에 있는지. custom(최근 N분)은 "지금"이 항상
    자기 자신 기준 구간 안이므로 full과 동일하게 하루 종일(09:00~SIMILARITY_WINDOW_END_TIME)
    수집하고, "몇 분 전부터 쓸지"는 계산 시점에 _similarity_points_in_period()에서 걸러낸다."""
    start = _shift_hhmm("09:00", _open_shift_sec(datetime.now(KST).date().isoformat()))
    return start <= now_str <= SIMILARITY_WINDOW_END_TIME


# ⭐ 2026-09-21 신규: 투자주체별(개인/외국인/기관) 독립 전략 + 대시보드 수동 설정.
#   STRATEGIES: 코스피 전체 순매수 누적금액의 증가/감소를 신호로 쓰는 세 가지 전략.
#   대시보드 설정(get_strategy_settings):
#     enabled   - 실제로 매매에 쓸 투자주체 목록(복수 선택). 선택된 전략은 서로 독립적으로
#                 자기 포지션 원장(strategy_ledger.json)을 가지고 매매한다.
#                 선택되지 않은 주체도 측정/표시/그래프는 계속된다(매매만 안 함).
#     directions- 주체별 매매 방향. follow = 증가→KODEX200 / 감소→인버스(기본),
#                 reverse = 증가→인버스 / 감소→KODEX200.
# get_check_interval()과 동일한 폴백 구조(TTL 캐시 → 메모리 캐시 → 로컬 파일 캐시 → 기본값).
# 값을 못 읽어도 예외를 던지지 않는다. 기본값은 "개인만 매매, follow" - 종전 동작과 같다.
STRATEGIES = (
    # ⭐ 2026-09-22 변경: 신호 기준을 순매수 "수량"에서 순매수 "금액(대금)"으로 전환
    # (사용자 요청). kis_client_v2.py의 get_investor_trend_market()이 이제
    # *_ntby_amt 키로 금액을 돌려준다(_MARKET_TREND_AMOUNT_FIELD_CANDIDATES 참조).
    {"key": "personal", "name": "개인", "field": "prsn_ntby_amt"},
    # ⭐ 2026-10-12 신규: 개인반전 - 개인 순매수 누적금액에 부호(-1)를 곱한 값을 신호/그래프 값으로 쓴다
    # (개인이 증가하면 개인반전은 감소). 자기 원장/방향/매매 적용 설정을 따로 가진다.
    # 다수결/2개조합/유사도최고의 투표 대상(VOTER_KEYS)에는 포함되지 않는다.
    {"key": "personal_rev", "name": "개인반전", "field": "prsn_ntby_amt", "sign": -1},
    {"key": "foreign", "name": "외국인", "field": "frgn_ntby_amt"},
    {"key": "institution", "name": "기관", "field": "orgn_ntby_amt"},
)
STRATEGY_KEYS = tuple(st["key"] for st in STRATEGIES)
STRATEGY_NAME = {st["key"]: st["name"] for st in STRATEGIES}
STRATEGY_FIELD = {st["key"]: st["field"] for st in STRATEGIES}
STRATEGY_SIGN = {st["key"]: st.get("sign", 1) for st in STRATEGIES}
# ⭐ 2026-10-14 변경: 다수결 투표 대상에서 "개인"을 빼고 "개인반전"으로 교체(사용자 요청).
VOTER_KEYS = ("personal_rev", "foreign", "institution")  # 다수결의 투표 대상(개인 → 개인반전으로 교체)
# ⭐ 2026-10-14 신규: 2개 조합은 개인/개인반전/외국인/기관 4개 중 정확히 2개를 고른다(개인반전 추가).
# 유사도 최고(자동)는 STRATEGY_KEYS 전체(개인/개인반전/외국인/기관)가 후보다.
PAIR_CHOICE_KEYS = STRATEGY_KEYS


def _count_voters(keys=None) -> tuple:
    """수량가중(같은 방향 주체 수)에 쓸 투표 대상. 기본은 VOTER_KEYS(개인반전/외국인/기관).
    keys(2개 조합의 선택 주체 / 유사도 최고 주체)에 \"개인\"이 있고 \"개인반전\"이 없으면
    개인반전 자리에 개인을 넣어 센다(개인과 개인반전은 항상 반대 방향이라 둘 다 세면 중복)."""
    voters = list(VOTER_KEYS)
    if keys and "personal" in keys and "personal_rev" not in keys:
        voters = ["personal" if k == "personal_rev" else k for k in voters]
    return tuple(voters)


def _trend_val(trend: dict, key: str):
    v = trend.get(STRATEGY_FIELD[key])
    if v is None:
        return None
    return v * STRATEGY_SIGN.get(key, 1)

TRADE_DIRECTION_FOLLOW = "follow"
TRADE_DIRECTION_REVERSE = "reverse"
TRADE_DIRECTION_DEFAULT = TRADE_DIRECTION_FOLLOW

# ⭐ 2026-09-22 신규: 개인/외국인/기관 "다수결(합의)" 모드.
#   개별(individual) 모드 - 종전 동작. 대시보드에서 선택한 주체들이 각자 독립적으로
#     자기 신호(증가/감소)에 따라 자기 몫만 매매한다(_run_strategy_trade 개별 호출).
#   다수결(consensus) 모드 - 신규. 개인/외국인/기관 3개 신호 중 "방향이 뚜렷한(up/down)"
#     것이 2개 이상 같은 방향이면 그 방향을 "합의 신호"로 보고, 합의 전용 포지션
#     원장(CONSENSUS_KEY)으로 매매한다. 증가 다수결→KODEX200 매수/감소 다수결→인버스 매수가
#     기본(follow)이며, 대시보드에서 방향을 수동으로 reverse(반대)로 바꿀 수 있다.
#   두 모드는 동시에 매매하지 않는다 - 대시보드의 "매매 방식" 라디오로 하나만 선택한다.
# ⭐ 2026-09-23 신규: "2개 조합(pair)" 모드 추가. consensus는 3개 중 "자동으로 정해지는"
#   2개 이상 합의였다면, pair는 사용자가 대시보드에서 개인/외국인/기관 중 정확히 2개를
#   직접 골라서(예: "개인+기관"만) 그 둘이 같은 방향(둘 다 up 또는 둘 다 down)일 때만
#   매매한다. 나머지 1개는 측정/표시만 되고 이 모드의 신호 판단에는 아예 관여하지 않는다.
#   consensus와 마찬가지로 개별 원장과 다른 전용 포지션 원장(PAIR_KEY)을 쓴다.
#   세 모드(individual/consensus/pair)는 동시에 매매하지 않는다 - 라디오로 하나만 선택.
STRATEGY_MODE_INDIVIDUAL = "individual"
STRATEGY_MODE_CONSENSUS = "consensus"
STRATEGY_MODE_PAIR = "pair"
# ⭐ 2026-09-23 신규: "유사도 최고(자동)" 모드. 개인/외국인/기관 중 그 시점에 유사도
# (지수와의 방향 일치율, 1분 고정 간격 표본으로 계산 - get_similarity_period() 참조)가
# 가장 높은 주체 하나를 매 체크마다 자동으로 골라, 그 주체의 신호로 매매한다. 체크마다
# 가장 높은 주체가 바뀔 수 있어 "자동 전환"이며, 포지션은 항상 전용 원장(SIMILARITY_KEY)
# 하나로 관리한다(전환돼도 개인/외국인/기관 개별 원장을 건드리지 않음).
STRATEGY_MODE_SIMILARITY = "similarity"
# ⭐ 2026-10-11: 대시보드 서버(simple_dashboard_server_v2.py)는 지수반등/B8b도 다른 방식과 동일하게
# "매매 방식" 라디오 중 하나로 편입해 배타적으로 취급한다(병행 안 됨). 이 값들이 VALID에 없으면
# 서버가 보낸 mode가 무시돼 기본값(individual)로 돌아가 개별 매매가 병행 실행되던 문제가 있었다.
STRATEGY_MODE_IDX_MOMENTUM = "idx_momentum"
STRATEGY_MODE_B8B = "b8b"
# ⭐ 2026-10-11: A10b(신고·신저 근접 + 3표 중 2표 일치)도 같은 방식의 배타적 매매 방식으로 편입.
STRATEGY_MODE_A10B = "a10b"
# ⭐ 2026-10-18: S4 유사도 최고(60/30/0.50, 개인반전, H11컷) - A10b와 같은 방식의 병행 매매 방식.
STRATEGY_MODE_S4 = "s4"
# ⭐ 2026-10-18: S5U(S5+S5R 통합, 시가 기준 분기) - 지수 가격만 보는 독립 전략. 대시보드 mode == "s5u"에서 파생.
STRATEGY_MODE_S5U = "s5u"
# ⭐ 2026-10-21: A8 가격중립 3주체 합성(I=60, H10손절) - B8b/A10b/S4와 같은 방식의 병행 매매 방식.
STRATEGY_MODE_A8 = "a8"
# ⭐ 2026-10-21: A7a 외국인 순수 매매 추종(I=45, 개인반전확인, H12강도 2배 진입) - 같은 방식의 병행 매매 방식.
STRATEGY_MODE_A7A = "a7a"
STRATEGY_MODE_S15 = "s15"          # ⭐ 2026-12-09: 조합4개(1.개외기/수급·2.개반외기/수급·3.개반/수급·14 균등 4분할)
STRATEGY_MODE_AMOM = "amom"        # ⭐ 2026-12-12: A 모멘텀 전환(백테스트 v10 §0·§2, strategy_amom.py)
# ⭐ 2026-10-24: V 외국인+기관 합 vs 지수 괴리(역추세) + 개인반전확인 (I=10) - 리포트 2026-10-23 #3(H9청산) / #4(H11컷). 같은 방식의 병행 매매 방식.
STRATEGY_MODE_VH9 = "vh9"
STRATEGY_MODE_VH11 = "vh11"
# ⭐ 2026-10-24: 리포트 2026-10-23 나머지 상위 전략 7종(#1 S4p, #13 S6, #9 A2, #14 A4, #8 A7b, #7 A8n, #15 A8p) - V 와 같은 공용 뼈대(V_VARIANTS).
STRATEGY_MODE_S4P = "s4p"
STRATEGY_MODE_S6 = "s6"
STRATEGY_MODE_A2 = "a2"
STRATEGY_MODE_A4 = "a4"
STRATEGY_MODE_A7B = "a7b"
STRATEGY_MODE_A8N = "a8n"
STRATEGY_MODE_A8P = "a8p"
# ⭐ 2026-10-25: 리포트 2026-10-23 상세 해부 중 아직 없던 9종(X 확인 필터 변형 8 + A11 1). 같은 V_VARIANTS 뼈대에 "xf" 설정으로 얹는다.
#   xs4a=#1 S4 60/60/0.60 개인반전 X:prog_nonarb(역) 증폭 / xa11=#6 A11 I=60 X:rngpos 차단 / xvb=#7 V I=10 개인반전확인 X:prog_nonarb(역) 차단
#   xvc=#9 V ... X:prog_nonarb(역) 증폭 / xs4b=#34 S4 개인반전 X:spread 통합 / xs4c=#36 S4 개인반전 X:fut_oi 통합
#   xs4d=#41 S4 60/60/0.60(개인반전 없음) X:rngpos(역) 방어 / xs4e=#44 S4 개인반전 X:rngpos 차단 / xvd=#45 V ... X:prog_arb(역) 차단
# ⭐ 2026-11-14 신규: SW 변형 전략(리포트 cons-split v1.13.53~63 의 SW 변형 전부). 변형마다 레그 2개를 별도 원장으로 돌린다.
#   sw{이름}c = C7 레그(합의7) / sw{이름}x = 전환 레그(A7b 또는 A8p 유지 방향 추종). C7 미포함 변형(kix·kfx)은 x 레그만 있다.
#   swpre = 사전C7(09:50 C7 풀 비중 진입 → 10:00 전량 청산). 리포트의 "사전C7 + 변형"(sw_p·ki_p·kf_p·kix_p·kfx_p)은 사전C7 구간 손익이 변형과 무관하게
#           같으므로 원장을 따로 만들지 않고 swpre 를 해당 변형과 함께 켜서 재현한다(같은 주문이 중복되는 것을 막기 위해).
#   hand=True 변형: C7 레그를 09:50 부터 풀 비중(수량 x2)으로 운용하다 10:00 판정 뒤 절반으로 줄인다(부분 청산, 리포트의 09:50 전환).
SWV_C7_SUBS = ("s6", "a2", "a4", "a7b", "a8", "a8p", "b8b")
# ⭐ 2026-11-17 신규: 조합 1위(cc1) + SW 조합1위 교체(sw1c/sw1x). 리포트 cons-split v1.13.72 "종합 전략 순위 ③ 조합 전체 탐색" 1위 조합 = a7a·a2_45·xa11·s6·a4_10 (2표/5종, 확인 2분).
#   a7a = A7a I45 / a2_45 = A2 I45(첫 평가 09:50·15:19까지) / xa11 = A11 I60 고저위치 차단 / s6 = S6 60/30/0.30 H11컷 / a4_10 = A4 I10 개인반전확인 H11컷.
#   a2_45·a4_10 은 단독 전략이 아니라 합의 하위 전용이므로 V_VARIANTS 에 넣지 않고(원장·설정·체크박스가 생기지 않게) 아래 별도 표에 둔다.
CC1_SUBS = ("a7a", "a2_45", "xa11", "s6", "a4_10")
CC1_NEED = 2
# ⭐ 2026-11-22 신규: 시작시각 3분할 진입(앙상블) - (시각, 목표 비중). 10:00 에 1/3, 10:05 에 2/3, 10:10 부터 전량. 신호·청산 규칙은 그대로이고 신규 진입/추가 수량만 나눠 채운다.
#   리포트 검증(38거래일, 위험관리5 끔): 현행 합계 4,811bp·샤프 0.92·MDD -190bp → 3분할 4,939bp·샤프 1.07·MDD -39bp. 효과는 수익 증가가 아니라 손실 축소(t≈0.4)이므로 가상매매로 20거래일 이상 확인 후 실매매로 올릴 것.
#   끄려면 CC1_RAMP = () 로 비운다.
CC1_RAMP = (("10:00:00", 1.0 / 3.0), ("10:05:00", 2.0 / 3.0), ("10:10:00", 1.0))
TOP4_RAMP = CC1_RAMP           # 4종1위(top4)도 5종과 같은 3분할
CC3_RAMP = CC1_RAMP            # 조합3(3종1위)도 같은 3분할(전략별로 따로 바꿀 수 있게 별도 이름, 튜플이라 서로 영향 없음)
CN_RAMP_CATCHUP_SEC = 180      # 전량 시각 이후 이 시간(초) 안에서만 부족 수량을 채운다(체결 실패 재시도용, 그 뒤 매분 수량 대조 방지)
# ⭐ 2026-11-17 신규: 조합 2위(cc2) + SW 5종2위 교체(sw2c/sw2x). 리포트 cons-split v1.13.72 "종합 전략 순위 ③ 조합 전체 탐색" 2위 조합 = a2_45·a10b_5_2·xa11·s6_60_60_30·a4_60·s6·a4_10 (3표/7종, 확인 2분).
#   a2_45 = A2 I45 / a10b_5_2 = A10b I5 2표 일치(실매매 a10b 설정과 별개로 고정) / xa11 = A11 I60 고저위치 차단 / s6_60_60_30 = S6 60/60/0.30 H11컷 /
#   a4_60 = A4 I60 개인반전확인 H11컷 / s6 = S6 60/30/0.30 H11컷 / a4_10 = A4 I10 개인반전확인 H11컷.
#   a2_45·a10b_5_2·s6_60_60_30·a4_60·a4_10 은 단독 전략이 아니라 합의 하위 전용이므로 V_VARIANTS 에 넣지 않고(원장·설정·체크박스가 생기지 않게) 아래 별도 표에 둔다.
CC2_SUBS = ("a2_45", "a10b_5_2", "xa11", "s6_60_60_30", "a4_60", "s6", "a4_10")
CC2_NEED = 3
# ⭐ 2026-11-18 신규: 조합 3(cc3) = 리포트 cons-split v1.13.73 "종합 전략 순위 ③ 조합 전체 탐색" 1위 조합 = a2_45·xa11·s6_60_60_30 (2표/3종, 확인 2분).
#   v1.13.72 의 1위였던 cc1(a7a·a2_45·xa11·s6·a4_10)은 v1.13.73 에서 2위가 됐고 구성은 그대로다(cc1 은 건드리지 않았다).
#   a2_45 = A2 I45 / xa11 = A11 I60 고저위치 차단 / s6_60_60_30 = S6 60/60/0.30 H11컷. 세 하위 전략 모두 cc1·cc2 가 이미 쓰는 정의를 그대로 재사용한다(새 하위 전략 없음).
CC3_SUBS = ("a2_45", "xa11", "s6_60_60_30")
CC3_NEED = 2
# ⭐ 2026-11-19 신규: 조합 순위 5종 1위(top5) / 4종 1위(top4) = 리포트 cons-split v1.13.81 "조합 순위 요약 - 5종·4종·3종 각 1·2위" 의 5종 1위·4종 1위(둘 다 2표, 확인 2분).
#   5종 1위 = xa11·a7a·s6·a2_45·a4_10 (구성은 조합1위 cc1 과 같다 - 신호는 같고 원장·설정만 따로) / 4종 1위 = xa11·s6·a2_45·a4_10.
#   하위 전략은 모두 cc1·cc2 가 이미 쓰는 정의를 재사용한다(새 하위 전략 없음). 37거래일 표본에서 사후에 고른 순위(선택 편향)이므로 가상매매로 먼저 검증할 것.
TOP5_SUBS = ("xa11", "a7a", "s6", "a2_45", "a4_10")
TOP5_NEED = 2
TOP4_SUBS = ("xa11", "s6", "a2_45", "a4_10")
TOP4_NEED = 2
CN_EXTRA_SUBS = {
    "a2_45": {"kind": "a2", "interval": 45, "first_eval": "09:50:00", "last_eval": "15:19:00"},
    "a4_10": {"kind": "a4", "interval": 10, "first_eval": "09:50:00", "last_eval": "14:29:59"},
    "a4_60": {"kind": "a4", "interval": 60, "first_eval": "09:50:00", "last_eval": "14:29:59"},
    "a10b_5_2": {"kind": "a10b", "interval": 5, "first_eval": "09:50:00", "last_eval": "15:19:00", "min_votes": 2},
    "s6_60_60_30": {"kind": "s6", "interval": 60, "first_eval": "09:50:00", "last_eval": "14:29:59", "window": 60, "threshold": 0.30},
}
SWV_DEFS = (
    ("tri", "삼각", False, "상승 판정인데 10:00 A7b 유지 방향이 인버스면 상승 레그(C7+A7b)를 C7 단독으로 교체(하락·데드존은 기본과 같음)"),
    ("hand", "전환", True, "C7 을 09:50 부터 풀 비중으로 운용하다 10:00 에 판정대로 비중을 절반으로 줄이고 상대 레그 진입(데드존은 C7 풀 비중 유지)"),
    ("fl", "수급판정", False, "10:00 외국인+기관 누적 순매수 부호로 판정(+ 이면 C7+A7b / 아니면 C7+A8p / 자료 없으면 C7 단독) - 지수 판정 대신 수급으로 구간을 정한다"),
    ("flh", "수급판정+전환", True, "수급판정(외국인+기관 10:00 누적 부호) + 09:50 C7 풀 비중 보유 후 10:00 에 절반으로 줄이며 상대 레그 진입"),
    ("ki", "기관필터", False, "상승 판정일에 10:00 기관 누적 순매수가 + 일 때만 C7+A7b, 아니면 C7 단독(하락 판정·데드존은 기본과 같음)"),
    ("kf", "기관외인필터", False, "상승 판정일에 10:00 기관·외국인 누적 순매수가 모두 + 일 때만 C7+A7b, 아니면 C7 단독"),
    ("kix", "C7제외·기관", False, "C7 미포함: 상승 판정+기관(+) 이면 A7b 단독 / 하락 판정이면 A8p 단독 / 데드존·조건 미충족은 무거래"),
    ("kfx", "C7제외·기관외인", False, "C7 미포함: 상승 판정+기관·외국인(+) 이면 A7b 단독 / 하락 판정이면 A8p 단독 / 데드존·조건 미충족은 무거래"),
    ("cl", "C7롱 A7b전환", True, "09:50 C7 풀 보유 → 10:00 판정이 상승이고 그 시각 C7 이 롱일 때만 C7+A7b 로 전환(하락 판정은 기존 C7+A8p, 데드존은 C7 유지)"),
    ("clu", "C7롱 A7b전환(상승만)", True, "09:50 C7 풀 보유 → 상승 판정+C7 롱일 때만 C7+A7b 전환, 하락 판정도 C7 유지"),
    ("ck1", "기관+C7롱", True, "09:50 C7 풀 보유 → 상승 판정+기관(+)+C7 롱일 때만 C7+A7b 전환(하락 판정은 기존 C7+A8p)"),
    ("ck2", "기관외인+C7롱", True, "09:50 C7 풀 보유 → 상승 판정+기관·외국인(+)+C7 롱일 때만 C7+A7b 전환(하락 판정은 기존 C7+A8p)"),
    ("ck1u", "기관+C7롱(상승만)", True, "09:50 C7 풀 보유 → 상승 판정+기관(+)+C7 롱일 때만 C7+A7b 전환, 하락 판정은 C7 유지"),
    ("ck2u", "기관외인+C7롱(상승만)", True, "09:50 C7 풀 보유 → 상승 판정+기관·외국인(+)+C7 롱일 때만 C7+A7b 전환, 하락 판정은 C7 유지"),
    ("pg", "PC게이트", False, "10:00 판정(상승·하락)과 개인 반대매매(직전 W분 개인 순매수 증가→인버스 / 감소→KODEX200, 09:50 슬롯→없으면 10:00 슬롯)가 그 시각 들고 있을 방향이 어긋난 '충돌일'에만 SW 비중을 SWPC_GATE_SCALE 배(기본 0.5, 0=그날 SW 생략)로 줄임(데드존·PC 무방향일은 기본 SW 와 같음)"),
    ("pgh", "PC게이트+전환", True, "PC게이트(충돌일 SW 비중 축소) + C7 을 09:50 부터 풀 비중으로 운용하다 10:00 에 판정대로 비중을 줄이고 상대 레그 진입(충돌일은 SWPC_GATE_SCALE 배, 0 이면 10:00 전량 청산)"),
)
SWV_X_ONLY = ("kix", "kfx")           # C7 레그가 없는 변형
SWV_PRE_KEY = "swpre"
SWV_LABELS = {n: lb for n, lb, _h, _d in SWV_DEFS}
SWV_LABELS["pre"] = "사전C7"
SWV_C_KEYS = tuple(f"sw{n}c" for n, _l, _h, _d in SWV_DEFS if n not in SWV_X_ONLY)
SWV_X_KEYS = tuple(f"sw{n}x" for n, _l, _h, _d in SWV_DEFS)
# ⭐ 2026-11-22 신규: SW + 개인 반대매매 게이트(swpg/swpgh). 충돌일 SW 비중 배수(0=생략)·개인 순매수 관찰 길이(분)는 고정값 설정(SW게이트 그룹)에서 바꾼다. 당일 판단은 처음 한 번 계산해 고정한다(중간에 바꿔도 그날은 유지).
SWPC_GATE_NAMES = ("pg", "pgh")
SWPC_GATE_SCALE = 0.5
SWPC_GATE_W = 45
_SWPC_GATE_CACHE: dict = {}
SWV_ALL_KEYS = tuple(k for n, _l, _h, _d in SWV_DEFS for k in ((() if n in SWV_X_ONLY else (f"sw{n}c",)) + (f"sw{n}x",))) + (SWV_PRE_KEY,)

XF_KEYS = ("pcm", "pcn", "pc8", "pce", "pcs", "pcw", "pcf", "top4", "xs4a", "xa11", "xvb", "xvc", "xs4b", "xs4c", "xs4d", "xs4e", "xvd", "a2a4v", "c6", "c13", "c7", "c11", "c5", "cmax", "cmin", "cc1", "cc2", "cc3", "cb3", "swc", "swx", "sw1c", "sw1x", "sw2c", "sw2x", "sw3c", "sw3x", "sw4c", "sw4x", *SWV_ALL_KEYS, "m7", "m11", "m5")   # 2026-10-29: a2a4v = A2+A4+V 합의(2/3) 청산형(공용 뼈대 kind=c3, X 필터 없음) / c6 = 6종 합의(kind=cn, 합의 청산+확인 2분) / c13 = 13종 합의(같은 규칙)
STRATEGY_MODE_DEFAULT = STRATEGY_MODE_INDIVIDUAL
# 표시/표준 순서 = 계열별 정리(각 계열의 첫 번째가 대표): 기본 흐름(개별·2개조합·유사도) → V 괴리 역추세(V-H9) → S 리더추종(S4p 60/60/0.60)
#   → 슬롯 투표·합의(다수결·A10b·B8b) → 주체 단독 추종(A11·A7a·A2·A4·A7b) → A8 합성(A8) → 지수 가격(지수반등·S5U). 같은 계열은 신호가 겹치므로 대표 위주로 실매매.
STRATEGY_MODE_VALID = ("pcm", "pcn", "pc8", "pce", "pcs", "pcw", "pcf", "top4", "individual", "pair", "similarity", "vh9", "vh11", "xvb", "xvc", "xvd", "a2a4v", "c6", "c13", "c7", "c11", "c5", "cmax", "cmin", "cc1", "cc2", "cc3", "cb3", "swc", "swx", "sw1c", "sw1x", "sw2c", "sw2x", "sw3c", "sw3x", "sw4c", "sw4x", *SWV_ALL_KEYS, "m7", "m11", "m5", "s4p", "s4", "s6", "xs4a", "xs4b", "xs4c", "xs4d", "xs4e", "consensus", "a10b", "b8b", "xa11", "a7a", "a2", "a4", "a7b", "a8", "a8n", "a8p", "idx_momentum", "s5u", "s15", "amom")

CONSENSUS_KEY = "consensus"                # 다수결 전략의 원장/전략 키(개인/외국인/기관과 별개)
STRATEGY_NAME[CONSENSUS_KEY] = "합의(다수결)"
CONSENSUS_MIN_AGREE = 2                    # 3개 중 이 개수 이상 같은 방향이면 합의로 본다("2개가 같은 방향이면")

PAIR_KEY = "pair"                          # 2개 조합(수동 선택) 전략의 원장/전략 키
STRATEGY_NAME[PAIR_KEY] = "2주체 조합(수동)"
PAIR_KEYS_DEFAULT = ("personal", "foreign")  # 대시보드에서 아무것도 고르지 않았을 때의 기본 조합

SIMILARITY_KEY = "similarity_top"          # 유사도 최고(자동) 전략의 원장/전략 키
STRATEGY_NAME[SIMILARITY_KEY] = "유사도 최고(자동)"

# ⭐ 2026-09-26 신규: "전략5(지수반등)" - 개인/외국인/기관 순매수와 무관하게 코스피 지수
# 가격 흐름만 보고 인버스 하나만 매매하는 독립 전략. 매매 방식(1~4: 개별/다수결/2개조합/
# 유사도최고) 라디오와 무관하게 대시보드에서 따로 켜고 끄며(idx_momentum_enabled), 켜져
# 있으면 어느 방식을 고르든 항상 병행 실행된다. 전용 포지션 원장(IDX_MOMENTUM_KEY)을 쓴다.
#   진입: 당일 갱신 중인 지수 최저가(day_low) 대비 +idx_momentum_entry_pct%(기본 0.15%)
#         이상 오르면 인버스를 get_trade_qty(INVERSE_SYMBOL)만큼 매수.
#   청산: 보유 중 진입 후 최고가(entry_high, 보유 중 계속 갱신) 대비
#         -idx_momentum_exit_pct%(기본 0.40%) 이상 내려오면 전량 매도.
IDX_MOMENTUM_KEY = "idx_momentum"
STRATEGY_NAME[IDX_MOMENTUM_KEY] = "지수반등(전략5)"
IDX_MOMENTUM_ENTRY_PCT_DEFAULT = 0.15
IDX_MOMENTUM_EXIT_PCT_DEFAULT = 0.40
IDX_MOMENTUM_REARM_AFTER_EXIT = False   # True면 청산 후 저점 기준을 청산 시점 지수로 다시 잡는다(S5U_REARM_AFTER_EXIT와 동일 방식). False=종전대로 당일 저점 유지.

# ⭐ 2026-10-11 신규: "B8b 일중범위 돌파 + 3주체 투표(2표 이상)" - 전략5와 같은 독립 병행 전략.
#   대시보드 "매매 방식"에서 "B8b"를 체크하면("b8b" in modes) 켜지고, 함께 체크한 다른 방식과 각자의 원장으로 병행 매매한다.
#   전용 원장(B8B_KEY)을 쓰고, 1분 표본 이력(intraday_similarity_history_*.json)의 지수/3주체 누적을
#   읽어 평가 시각(09:50부터 I분마다, 마지막 15:19)에만 판단한다. 롱=KODEX200 매수, 인버스=인버스 매수.
#   신호: 지수 일중 범위 내 위치 pos < edge → 인버스(d=-1), pos > 1-edge → 롱(d=+1).
#   투표: 직전 I분 누적 순매수 변화 Δ로 개인 sign(Δ)=-d, 외인 sign(Δ)=d, 기관 sign(Δ)=d 각 1표, 2표 이상이면 진입.
#   무신호/같은 방향이면 유지, 반대 신호면 청산 후 즉시 반대 진입. 종가 청산은 기존 15:25 전량청산이 처리한다.
B8B_KEY = "b8b"
STRATEGY_NAME[B8B_KEY] = "B8b 일중범위돌파+3주체투표"
B8B_EDGE = 0.25                  # 권장 기본값(이웃 0.20~0.30). 대안: I=20, edge=0.20
B8B_INTERVAL_MIN = 45            # 평가 간격(분)
B8B_FIRST_EVAL = "09:50:00"      # 첫 평가 시각(09:20 + 30분)
B8B_LAST_EVAL = "15:19:00"       # 마지막 평가 시각
B8B_MIN_VOTES = 2                # 진입에 필요한 최소 표 수
# 1회 진입 수량: 고정 금액이 아니라 대시보드 "매매 고정수량"(KODEX200/인버스 수기 입력값, get_trade_qty)을 그대로 쓴다.
B8B_GAP_HOLD_SEC = 120           # 변화 측정 구간(I분) 안에 1분 표본 간격이 이 초를 넘는 공백이 있으면 신호 보류(0=미사용)
B8B_SLOT_LAG_SEC = 120           # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀
# 일 손실한도는 대시보드 "일일 손실한도"(수기 입력, loss_limit_b8b_krw)로 설정한다. 기본 15,000원(0=미사용). _loss_limit_b8b() 참조.
B8B_HOLD_ON_LATE_OPEN = False    # True면 첫 표본이 09:01 이후인 날(시초 누락)은 신호 보류. False면 경고만 하고 리베이스해서 사용

# ⭐ 2026-10-11 신규: "A10b 신고·신저 근접 + 3표 중 2표 일치" - B8b와 같은 뼈대의 독립 전략.
#   대시보드 "매매 방식"에서 "A10b"를 체크하면("a10b" in modes) 켜지고, 함께 체크한 다른 방식과 각자의 원장으로 병행 매매한다.
#   전용 원장(A10B_KEY)을 쓰고, 1분 표본 이력의 지수/3주체 누적을 읽어 평가 시각(09:50부터 I분마다, 마지막 15:19)에만 판단한다.
#   신호(분 단위 지수 기준): p=현재 분 지수, hi/lo=09:00~현재 분의 분 단위 지수 최대/최소.
#     표: 기관 sign(Δ기관), 외국인 sign(Δ외국인), 개인반전 -sign(Δ개인) (Δ = 현재 분 - I분 전 누적, 0은 기권)
#     상승 표 u, 하락 표 d.  롱(+1): p >= hi*(1-TOL) 이고 u >= 2 / 인버스(-1): p <= lo*(1+TOL) 이고 d >= 2. 롱 조건을 먼저 본다.
#   매매: 무신호=유지, 무포지션+신호=진입, 반대 신호=청산 후 즉시 반대 진입, 같은 방향=무시. 15:19 이후 신규/전환 없음.
#   손절/익절 없음(백테스트하지 않음). 종가 청산은 기존 15:25 전량청산이 처리한다.
#   ※ 백테스트는 "신호 시각 60초 뒤 가격 + 0.5틱 불리" 체결을 가정했다. 실거래는 신호 판단 직후 시장가(실제 체결가)이다.
A10B_KEY = "a10b"
STRATEGY_NAME[A10B_KEY] = "A10b 신고신저근접+3표2표일치"
A10B_TOL = 0.001                 # 허용폭 0.10% (0.02%는 거래가 적고 일관되지 않음)
A10B_INTERVAL_VALID = (5, 10, 15, 20, 30, 45, 60)   # 대시보드(a10b_interval_min)에서 고를 수 있는 값(2026-10-16: 5/10/15 → 5~60분으로 확장)
A10B_INTERVAL_MIN = 5            # I: 판단 간격(대시보드 설정이 없을 때의 기본값) = 변화 측정 구간(분). 5/10/15 중 선택 (8일 백테스트 총손익 5분 +68,196 / 10분 +65,732 / 15분 +57,656원)
A10B_FIRST_EVAL = "09:50:00"     # 첫 평가 시각(09:20 + 30분)
A10B_LAST_EVAL = "15:19:00"      # 마지막 평가 시각(15:20부터 동시호가라 신규 진입/전환 없음)
A10B_MIN_VOTES = 2               # 일치 표 수 (3표 모두를 보려면 3)
# 1회 진입 수량: B8b와 동일하게 대시보드 "매매 고정수량" 수기 입력값(get_trade_qty)을 사용한다.
A10B_GAP_HOLD_SEC = 120          # 변화 측정 구간(I분) 안에 1분 표본 간격이 이 초를 넘는 공백이 있으면 신호 보류(0=미사용)
A10B_SLOT_LAG_SEC = 120          # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀
# 일 손실한도는 대시보드 "일일 손실한도"(수기 입력, loss_limit_a10b_krw)로 설정한다. 기본 0=미사용. _loss_limit_a10b() 참조.
A10B_HOLD_ON_LATE_OPEN = False   # True면 첫 표본이 09:01 이후인 날(시초 누락)은 신호 보류. False면 경고만 하고 리베이스해서 사용

# ⭐ 2026-10-18 신규: "S4|60/30/0.50|개인반전|H11컷" (일일 백테스트 리포트 2026-10-16, 13거래일, 등급 B*, 잠정 후보 - 통계적 검증 전).
#   A10b와 같은 뼈대의 독립 전략. 전용 원장(S4_KEY), 1분 표본 이력(지수/개인/외국인/기관 누적)으로 평가 시각에만 판단한다.
#   평가 시각: 09:20 + W분 = 09:50부터 I분(60분)마다 → 09:50/10:50/11:50/12:50/13:50 (14:50은 H11로 신규·전환 금지).
#   신호: ① 최근 W분(30분)을 1분씩 나눠, 지수가 오른 분에 주체 누적도 늘었거나 내린 분에 같이 줄었으면 "일치"(둘 중 하나라도 변화 없는 분은 제외).
#         ② 일치율 = 일치 분 / 유효 분. 개인·외국인·기관 중 최고가 S4_THRESHOLD(0.50) 이상이면 리더(동률은 개인반전→외국인→기관 순).
#         ③ 리더의 최근 I분 누적 변화: 증가 → 롱(KODEX200), 감소 → 인버스. 개인은 반전(개인 누적의 부호를 뒤집어 ①②③ 모두 적용).
#   H11컷: 14:30 이후 신규 진입/전환 금지(보유분은 15:25 전량청산이 처리). 무신호=유지, 반대 신호=청산 후 반대 진입, 같은 방향=유지.
#   ※ 백테스트는 "신호 60초 뒤 가격 + 호가 불리" 체결을 가정했다. 실거래는 신호 판단 직후 시장가이다.
S4_KEY = "s4"
STRATEGY_NAME[S4_KEY] = "S4 유사도최고 60/30/0.50 개인반전"
S4_INTERVAL_MIN = 60             # I: 판단 간격 = 변화 측정 구간(분)
S4_WINDOW_MIN = 30               # W: 일치율 관찰창(분). 첫 신호 = 09:20 + W
S4_THRESHOLD = 0.50              # 리더 최소 일치율(이상)
S4_FIRST_EVAL = "09:50:00"       # 09:20 + W(30분)
S4_LAST_ENTRY = "14:30:00"       # H11: 이 시각 이상(>=)의 평가 시각은 신규 진입/전환 금지(백테스트 t >= VAR_CUT)
S4_GAP_HOLD_SEC = 120            # 측정 구간 안에 1분 표본 간격이 이 초를 넘는 공백이 있으면 신호 보류(0=미사용)
S4_SLOT_LAG_SEC = 120            # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀
S4_HOLD_ON_LATE_OPEN = False     # True면 첫 표본이 09:01 이후인 날(시초 누락)은 신호 보류
# 일 손실한도는 대시보드 "일일 손실한도"(loss_limit_s4_krw)로 설정. 기본 0=미사용. _loss_limit_s4() 참조.

# ⭐ 2026-10-18 신규: "S5U|+0.2/-0.8" (일일 백테스트 리포트 2026-10-16, 13거래일). S5(지수반등)+S5R을 합친 전략.
#   당일 시가(그날 처음 관측된 지수) 기준으로 진입 시점에 어느 쪽을 쓸지 정한다.
#   진입 조건(공통): 당일 지수 저점(day_low) 대비 +S5U_ENTRY_PCT% 이상 반등.
#     지수 < 시가  → S5 : 인버스 매수(기존 "지수반등(전략5)"와 같은 로직).
#     지수 ≥ 시가  → S5R: KODEX200(롱) 매수, 손절 S5U_STOP_PCT%(진입 지수 대비) 추가.
#   청산(공통): 보유 중 진입 후 최고 지수 대비 -S5U_EXIT_PCT% 하락 시 전량 청산. 보유 중에는 시가 대비 위치가 바뀌어도 진입한 쪽 규칙을 유지한다.
#   1회 수량은 "매매 고정수량"(get_trade_qty), 전용 원장(S5U_KEY), 종가 청산은 기존 15:25 전량청산이 처리한다.
#   ※ 아래 두 가지는 리포트에 명시되지 않아 임의로 정한 값이다(S5U_REARM_AFTER_EXIT, S5U_LAST_ENTRY). 백테스트와 대조 후 조정할 것.
S5U_KEY = "s5u"
STRATEGY_NAME[S5U_KEY] = "S5U 시가분기(S5/S5R)"
S5U_ENTRY_PCT_DEFAULT = 0.2
S5U_EXIT_PCT_DEFAULT = 0.8
S5U_STOP_PCT_DEFAULT = 0.8
S5U_PCT_RANGE = (0.01, 5.0)
S5U_REARM_AFTER_EXIT = True      # True면 청산 후 저점 기준을 청산 시점 지수로 다시 잡는다(청산 직후 같은 반등으로 즉시 재진입 방지). False=기존 S5처럼 당일 저점 유지.
S5U_LAST_ENTRY = "15:19:00"      # 이 시각 이후 신규 진입 금지(15:20부터 동시호가)
# ⭐ v5.27(E3): True면 S5U의 "시가"와 S5U/지수반등의 "당일 저점"을 거래소 지수 응답의 시가/저가(get_index_detail, 추가 API 호출 없음)로 채운다.
#   종전엔 전략 시작시각(기본 09:30) 이후 처음 본 지수가 시가, 그 이후 관측값의 최솟값이 저점이라 09:00~09:30 움직임이 빠졌다
#   (백테스트는 "그날 처음 관측된 지수"=시가, 당일 저점 기준). False=종전 동작.
#   ⭐ v5.28: 기본 True로 변경. strategy_params.py v1.3 의 시뮬레이터(_sim_idx)가 "그날 처음 관측된 지수=시가, 전략 시작시각 이전 구간 포함 당일 저점"으로
#      계산하도록 바뀌었으므로, 실매매도 같은 정의(거래소 시가/저가)를 써야 최적값이 가정한 정의와 일치한다.
#      get_index_detail 이 없거나 조회가 실패하면 자동으로 종전 동작(시작시각 이후 관측값)으로 폴백한다. 되돌리려면 False.
INDEX_EXTREMES_FROM_EXCHANGE = True

# ⭐ 2026-09-26 신규: 리더선정(유사도 최고 주체 선정) 최소 임계값. 대시보드에서 수동 설정
# 가능(0.0~1.0, similarity_pct(0~100%) 기준으로는 threshold*100). 가장 높은 주체라도 이
# 값 미만이면 데이터부족과 동일하게 취급해 리더를 고르지 않는다(매매 없음).
SIMILARITY_LEADER_THRESHOLD_DEFAULT = 0.4

# ⭐ 2026-10-16 신규: 방식별 매매간격 + B8b/A10b 파라미터를 대시보드(strategy_settings)에서 바꿀 수 있게 한다.
#   interval_min_<방식>: 개별/다수결/2개조합/유사도최고 각자의 체크 간격(분). 0 = 공통 "매매간격"을 따른다.
#   b8b_interval_min / b8b_edge / b8b_min_votes, a10b_interval_min / a10b_tol / a10b_min_votes.
#   값이 없거나 범위를 벗어나면 위의 B8B_* / A10B_* 상수(기본값)로 돌아간다.
MODE_INTERVAL_KEYS = {STRATEGY_MODE_INDIVIDUAL: "interval_min_individual",
                      STRATEGY_MODE_CONSENSUS: "interval_min_consensus",
                      STRATEGY_MODE_PAIR: "interval_min_pair",
                      STRATEGY_MODE_SIMILARITY: "interval_min_similarity"}
MODE_INTERVAL_MIN_RANGE = (1, 120)      # 분
# ⭐ 2026-10-18 신규: 지수 가격만 보는 전략(지수반등/S5U)도 자기 체크 간격(분)을 가진다. 0 = 공통 매매간격.
#   (순매수 신호를 쓰지 않으므로 MODE_INTERVAL_KEYS(신호 방식 4종)와 분리해 둔다 - 신호 평가 루프에 섞이지 않게)
PRICE_MODE_INTERVAL_KEYS = {STRATEGY_MODE_IDX_MOMENTUM: "interval_min_idx_momentum",
                            STRATEGY_MODE_S5U: "interval_min_s5u"}
B8B_INTERVAL_MIN_RANGE = (5, 120)       # 분
B8B_EDGE_RANGE = (0.05, 0.49)
A10B_TOL_RANGE = (0.0001, 0.01)         # 0.01% ~ 1%
VOTES_VALID = (2, 3)

# ⭐ 2026-09-24 신규: 수량가중(qty_weight) 옵션 - 다수결/2개 조합/유사도 최고 세 방식에만 적용
#   (개별 매매는 영향 없음). 대시보드 "수량 가중"에서 선택한다(기본 off = 종전과 동일).
#   off         - 종전 동작. 신호가 나오면 항상 대시보드 설정수량(get_trade_qty) 그대로 매매.
#   agree_count - 개인/외국인/기관 3주체 중 "매매 신호와 같은 방향"인 주체 수에 따라
#                 설정수량에 배율을 곱해 매매한다(QTY_WEIGHT_RATIO_BY_AGREE):
#                 1개 같음→×100%, 2개 같음→×200%, 3개 같음→×300%.
#                 (1개만 같은 경우는 유사도 최고 모드에서만 가능)
#                 ⚠️ 3개 같음이면 설정수량의 3배까지 보유하므로 총 노출이 커진다
#                 (매수 직전 _clamp_buy_qty/MAX_TOTAL_POSITION_KRW 한도는 그대로 적용).
#                 ⭐ 매도는 "종목이 바뀔 때만"(KODEX200↔인버스 반전) 한다. 같은 방향이 이어질 땐
#                 목표보다 많이 보유 중이어도 줄이지 않고(감량 매도 없음), 부족분만 추가 매수한다.
QTY_WEIGHT_OFF = "off"
QTY_WEIGHT_AGREE = "agree_count"
QTY_WEIGHT_VALID = (QTY_WEIGHT_OFF, QTY_WEIGHT_AGREE)
QTY_WEIGHT_DEFAULT = QTY_WEIGHT_OFF
QTY_WEIGHT_RATIO_BY_AGREE = {1: 1.0, 2: 2.0, 3: 3.0}   # 같은 방향 주체 수 → 설정수량 배율

# 원장(포지션) 구조를 만들 때는 개인/외국인/기관 + 합의 + 2개조합 + 유사도최고 키까지 모두
# 포함한다(어느 모드로 매매하든 그 모드가 쓴 포지션은 항상 원장에 남기 때문에, 원장대조/평가손익
# 집계 등에서 누락되면 안 된다). 반면 코스피 순매수 "측정"(STRATEGY_KEYS 루프)은 여전히
# 개인/외국인/기관 3개뿐이다 - 합의/2개조합/유사도최고는 그 셋의 신호를 조합·선택할 뿐 스스로 측정하지 않는다.
# ⭐ 2026-10-21 신규: "A8|I=60|H10손절" (상세 백테스트 리포트 2026-10-20, 15거래일, 등급 C - 표본 15일 < 20일이라 판단 보류, 가상매매로 먼저 확인 권장).
#   가격중립 3주체 합성. 신호 = -개인e + 외국인e + 기관e, e = (주체 누적 순매수 I분 증감) - β × (지수 I분 증감).
#   β 는 오늘 이전 모든 날짜의 1분 이력으로 주체별 원점 회귀(백테스트 _beta_table 과 동일: 표본은 각 날 max(I,30)분부터). 이력이 없는 첫날은 무신호.
#   평가 시각: 09:20 + W(30분) = 09:50부터 I분(60분)마다 → 09:50/10:50/11:50/12:50/13:50/14:50. 점수 + 롱(KODEX200), - 인버스, 0 유지.
#   기본 규칙(백테스트 simulate): 반대 신호면 청산 후 반대 진입(스톱앤리버스), 같은 방향이면 유지, 무신호는 유지. 진입 시간 제한은 없다(15:25 전량청산이 처리).
#   H10 손절: 평가 시각마다 보유 ETF 가격이 진입가 대비 A8_STOP_PCT(0.8%) 이상 내려 있으면 그 평가에서 청산만 하고(재진입 없음),
#            같은 방향 신호는 신호가 꺼지거나 반대로 바뀔 때까지 재진입 금지. 손절은 평가 시각에만 확인한다(분 단위 감시 아님 - 백테스트와 동일).
#   ※ 백테스트는 "신호 뒤 호가 불리 체결 + 틱 슬리피지"를 가정했다. 실거래는 신호 판단 직후 시장가이다.
A8_KEY = "a8"
STRATEGY_NAME[A8_KEY] = "A8 가격중립3주체 I60 H10손절"
A8_INTERVAL_MIN = 60             # I: 판단 간격 = 증감 측정 구간(분)
A8_FIRST_EVAL = "09:50:00"       # 09:20 + W(30분)
A8_LAST_EVAL = "15:19:00"        # 이 시각 이후 평가 시각은 없다(백테스트 LAST)
A8_STOP_PCT = 0.8                # H10 손절폭(%) - 진입가(ETF) 대비
A8_GRID_SKIP_STALE = False       # 1분 격자(A8·A7a·A7b·A8p 등)에서 stale_idx 지수 표본을 제외(리포트 Day.grid 방식). 실매매는 False(종전 동작) 고정 - 리포트 기준 재현(_rb_replay_day) 동안에만 True 로 바꿔 끼운다
A8_GAP_HOLD_SEC = 120            # 측정 구간 안에 1분 표본 간격이 이 초를 넘는 공백이 있으면 신호 보류(0=미사용)
A8_SLOT_LAG_SEC = 120            # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀
# 일 손실한도는 대시보드 "일일 손실한도"(loss_limit_a8_krw)로 설정. 기본 0=미사용. _loss_limit_a8() 참조.

# ⭐ 2026-10-21 신규: "A7a|I=45|개인반전확인|H12강도" (상세 백테스트 리포트 2026-10-20, 15거래일, 등급 C - 표본 15일 < 20일이라 판단 보류, 가상매매로 먼저 확인 권장).
#   외국인 "순수" 매매 추종. e = (외국인 누적 순매수 I분 증감) - β × (지수 I분 증감),  β 는 오늘 이전 모든 날짜의 1분 이력으로 외국인만 원점 회귀(A8 과 같은 방식).
#   e > 0 이면 롱(KODEX200) / e < 0 이면 인버스 후보. e == 0 이거나 β 를 구할 과거 이력이 없는 첫날은 무신호(포지션 유지).
#   평가 시각: 09:50 + I(45분)마다 → 09:50/10:35/11:20/12:05/12:50/13:35/14:20/15:05 (하루 8번). 남은 포지션은 전량청산 시각에 정리.
#   개인반전확인: 같은 I분 동안 개인 누적 순매수 증감이 외국인 신호와 "반대"일 때만 진입. 개인도 같은 방향(또는 변화 0)이면 신호 없음 = 기존 포지션 유지.
#   H12강도: 신호 방향이 같은 I분 지수 증감 방향과 같고 |z| >= A7A_BOOST_Z 이면 평소 수량의 A7A_BOOST_MULT 배로 진입.
#            z = 백테스트 zd(): 당일 최근 90분(분 단위 I분 증감 시계열, 표본 15개 미만이면 0)에서 (마지막 I분 증감 - 평균) / 표준편차(ddof=0).
#            ⇒ 첫 평가(09:50)는 표본이 부족해 항상 1배.
#   기본 규칙: 반대 신호면 청산 후 반대 진입(스톱앤리버스), 같은 방향이면 유지(수량 조정 없음). H11컷(14:30 이후 신규 금지)은 이 변형에 없다.
#   ※ 2026-10-21 백테스트(daily_backtest_v5_44.py) 정의와 대조 완료: 개인반전확인 = 원시 개인 I분 증감 dp, (dp != 0 and -sgn(dp) == 신호방향) / H12 = _strength_mult + zd().
A7A_KEY = "a7a"
STRATEGY_NAME[A7A_KEY] = "A7a 외국인순수 I45 개인반전확인 H12강도"
A7A_INTERVAL_MIN = 45
A7A_FIRST_EVAL = "09:50:00"      # 09:20 + W(30분)
A7A_LAST_EVAL = "15:19:00"
A7A_GAP_HOLD_SEC = 120
A7A_SLOT_LAG_SEC = 120
A7A_BOOST_Z = 1.0                # H12강도: 지수 변화 z 기준(백테스트 H12 와 동일)
A7A_Z_WINDOW = 90                # zd() 관찰 길이(분)
A7A_Z_MIN_N = 15                 # zd() 최소 표본 수
A7A_BOOST_MULT = 2               # H12강도: 확신 구간 진입 배수(틀린 날은 손실도 이 배수) - 낮추려면 1 로 두면 H12 끔
# 일 손실한도는 대시보드 "일일 손실한도"(loss_limit_a7a_krw)로 설정. 기본 0=미사용. 2배 진입이 있으므로 설정을 권장한다.

# ⭐ 2026-12-09 신규: 조합4개 = 1.개외기/수급 · 2.개반외기/수급 · 3.개반/수급 · A1(2026-12-25 전략14 대체) 균등 4분할 (명세: 전략15_프롬프트_1530_개정14, 계산은 strategy15.py).
#   4개 레그(s15a 1.개외기/수급 / s15b 2.개반외기/수급 / s15c 3.개반/수급 / s15d A1)는 각자 전용 원장을 갖고 독립 운용한다. 대시보드의 "조합4개" 행(S15_SUM_KEY)은 4개 레그의 합산 표시용이다(원장 없음).
#   켜고 끄기: 매매 방식(mode) "s15" 하나로 4개 레그를 함께 실매매(켬) / 가상매매(끔)한다(s15_enabled 파생).
#   평가: 첫 데이터 분(t=0) 기준 t=30,60,...,360 (정상일 09:30~15:00, 30분 간격). 각 레그 신호/최소보유/일 손실한도는 strategy15.LEG_SPECS 참조.
#   수량: 대시보드 "매매 고정수량"(조합4개 전체 규모) × S15_LEG_WEIGHT(0.25) = 레그당 수량(고정수량 4주면 레그당 1주, 1주 미만은 1주로 올림 - XF_CUT_QTY_MODE).
#   ⚠️ 명세와의 차이(실거래 제약): ① 체결은 평가 시각 직후 시장가(명세는 같은 분 종가·지연 0분) ② 마감 청산은 시스템 공통 15:25 전량청산(명세 15:30)
#       ③ 1분 격자는 평가 시각 "이하" 마지막 표본(룩어헤드 없음 - 명세 12-16의 보수 기준에 가까움) ④ 비용은 실제 수수료/슬리피지(명세 편도 2bp 가정)
#   ⚠️ 48거래일 표본으로 고른 파라미터이며 표본 안 성과는 낙관적이다(명세 8장). 평가 시작 시각(09:30 정렬)에 크게 의존한다. 처음엔 가상매매로 확인한 뒤 켜는 것을 권한다.
try:
    import strategies as S15
    S15_AVAILABLE = True
except Exception as _s15_err:          # 모듈이 없어도 나머지 전략은 종전대로 동작한다(조합4개만 쉼)
    S15 = None
    S15_AVAILABLE = False
    logger.warning(f"[조합4개] strategies.py 로드 실패 - 조합4개 비활성: {_s15_err}")
S15_SUM_KEY = "s15"
S15_LEG_KEYS = ("s15a", "s15b", "s15c", "s15d", "s15m")      # ⭐ 2026-12-12: s15m = 옵션 ① 의 A참조 레그(조합4개 합산 행에 포함)
STRATEGY_NAME[S15_SUM_KEY] = "조합4개 (1.개외기/수급·2.개반외기/수급·3.개반/수급·4.지수/1.0% 균등)"
STRATEGY_NAME["s15a"] = "조합4개-① 1.개외기/수급 (수익그룹 누적 · 보유90분)"
STRATEGY_NAME["s15b"] = "조합4개-② 2.개반외기/수급 (개인반대 수익그룹 30분 · 보유90분)"
STRATEGY_NAME["s15c"] = "조합4개-③ 3.개반/수급 (개인반대 30분 · 보유60분 · 한도200bp)"
STRATEGY_NAME["s15d"] = "조합4개-④ 4.지수/1.0% (09:30 · 30분)"
S15_LEG_WEIGHT = 0.25            # 레그당 수량 = 매매 고정수량 × 이 값(4분할 균등). 1.0 으로 두면 레그마다 고정수량 전체로 진입(4배 규모 주의)
S15_LAST_EVAL_SEC = 15 * 3600 + 19 * 60      # 이 시각 이후 평가 없음(15:25 전량청산 전)
S15_SLOT_LAG_SEC = 120           # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀
S15_COST_FRAC = 0.0002           # 손실한도 판정용 비용 가정(편도 2bp, 명세 2장) - 실제 수수료와 무관한 신호 판정용 값

# ⭐ 2026-12-12 신규: ① A 모멘텀 전환 전략(amom) 실매매  ② 조합4개(B) 선택 옵션 ①+② (백테스트 프롬프트 v10 §5-2·§5-3)
#   - A 모멘텀 전환: 기준시각 T0 의 KODEX200 대비 모멘텀 < 0 → 인버스, ≥ K → KODEX200, 사이는 유지. 지수필터 ON 이면 지수 < 전일종가일 때 KODEX200 금지(= 인버스).
#     계산은 strategy_amom.py(순수 함수, 2026-12-12 51거래일 백테스트로 A1/A2/A3 기준값 원 단위 재현). 기본값 = A2(09:30 / 3분 / K 0.2% / 지수필터 ON).
#     켜고 끄기: 매매 방식(mode) "amom"(amom_enabled 파생) 켬=실매매 / 끔=가상매매. 수량 = 대시보드 "매매 고정수량"(전액, 배수 1).
#   - 조합4개 옵션(settings.s15_opts, 기본 모두 꺼짐 = 종전 조합4개와 완전히 같다):
#       chase(②): 평가 시각 t 의 시가 대비 지수 등락(지수[t]/지수[0]-1) ≥ chase_bp(기본 100bp)이고 신호가 KODEX200 이면 신규 매수 차단(목표 0). 이미 KODEX200 보유 중이면 유지. 인버스는 차단 안 함. 4개 레그 모두 적용.
#       a_blend(①): 전일 B(s15a~s15d) 일손익 < 0 이면 당일 A2 를 a_blend_w(기본 50%) + B 를 (1-w) 로 섞는다. A 몫은 전용 레그 s15m(전용 원장)이 매매한다. 판정은 하루 한 번 고정(룩어헤드 없음).
#       ①+② 둘 다 켜면 ① 판정은 ② 가 적용된 B 의 전일 손익 기준(실제 운용한 기록이므로 자동으로 그렇게 됨).
#   ⚠️ 수량: B 레그 수량 = floor(고정수량 × 0.25 × (1-w)) 이며 1주 미만은 1주로 올림(XF_CUT_QTY_MODE=floor1). 고정수량이 작으면(<8주) ① 의 B 축소는 실제로 적용되지 않고(레그당 1주 유지) A 몫만 추가된다.
#   ⚠️ 표본 내 사후 결과(51일)이며 신규 40거래일 판정 전까지 소액 병행 관찰 대상(백테스트 v10 §5-3). 임계(100bp, 50%)는 신규일 결과로 다시 고르지 않는다.
try:
    import strategies as AM
    AM_AVAILABLE = True
except Exception as _am_err:           # 모듈이 없어도 나머지 전략은 종전대로 동작한다(A 전략과 옵션 ① 만 쉼)
    AM = None
    AM_AVAILABLE = False
    logger.warning(f"[A전략] strategies.py 로드 실패 - A 전략/조합4개 옵션 ① 비활성: {_am_err}")
AMOM_KEY = "amom"
S15M_KEY = "s15m"
S15_B_LEG_KEYS = ("s15a", "s15b", "s15c", "s15d")      # ① 의 "전일 B 일손익" = 이 4개 레그 합(s15m 제외)
STRATEGY_NAME[AMOM_KEY] = "지수/0.2% (T0 기준 KODEX200 → 인버스/KODEX200)"
STRATEGY_NAME[S15M_KEY] = "조합4개-⑤ A참조 (옵션① 전일 B<0 → 지수/0.2% 혼합)"
AMOM_PARAMS_DEFAULT = {"t0": "09:30", "interval": 3, "k": 0.2, "idx_filter": True}     # A2
S15_OPTS_DEFAULT = {"chase": False, "chase_bp": 100, "a_blend": False, "a_blend_w": 0.5}
S15_OPTS_BP_RANGE = (10, 1000)
S15_OPTS_W_RANGE = (0.1, 0.9)
AMOM_LAST_EVAL_SEC = 15 * 3600 + 19 * 60       # 이 시각 이후 체크 없음(15:25 전량청산 전, 조합4개와 같음)
AMOM_SLOT_LAG_SEC = 120

# ⭐ 2026-10-24 신규: "V|외+기합 vs 지수 괴리(역추세)|I=10|개인반전확인" 2종 (상세 백테스트 리포트 2026-10-23, 18거래일, #3 등급 B* / #4 등급 C -
#   표본 18일 < 20일이라 판단 보류, 노출보정 t<2 - 가상매매로 먼저 확인 권장).
#   신호(백테스트 리포트 정의): ① 최근 I분(10분) 외국인 누적 순매수 증감 + 기관 누적 순매수 증감 = 합(flow).
#            ② 합의 부호와 같은 I분 지수 증감의 부호가 서로 다를 때만 합의 방향으로 진입(역추세: 지수는 반대로 갔는데 큰손은 반대편이면 큰손이 맞다고 본다).
#               합>0 이면 롱(KODEX200), 합<0 이면 인버스. 방향이 같으면(또는 합/지수 변화가 0) 무신호 = 기존 포지션 유지.
#            ③ 개인반전확인: 같은 I분 동안 개인 누적 순매수 증감이 그 방향과 "반대"일 때만 진입(개인도 같은 방향이거나 변화 0 이면 무신호).
#   평가 시각: 09:20 + W(30분) = 09:50부터 I분(10분)마다.  β 추정이 필요 없어 과거 이력이 없는 첫날도 동작한다(A8/A7a 와 다름).
#   vh9  = #3  H9청산: 보유 중 반대 신호가 나오면 그 평가에서는 "청산만" 하고, 다음 평가에서 신호가 있으면 그때 새로 진입. 마지막 평가 15:10(≤15:19).
#   vh11 = #4  H11컷: 보유 중 반대 신호면 청산 후 즉시 반대 진입(스톱앤리버스). 14:30:00 이후(포함) 평가(=신규 진입)는 없다 → 마지막 평가 14:20. 남은 포지션은 전량청산 시각에 정리.
#   ※ 백테스트는 "신호 뒤 약 1분 뒤 호가 불리 체결 + 수수료"를 가정했다. 실거래는 신호 판단 직후 시장가이다.
#   ※ 지수 증감이 정확히 0 인 경우의 처리(무신호)는 리포트 문장 기준 해석이다 - 백테스트 스크립트와 대조 필요(드문 경우).
VH9_KEY = "vh9"
VH11_KEY = "vh11"
STRATEGY_NAME[VH9_KEY] = "V 외+기괴리역추세 I10 개인반전확인 H9청산"
STRATEGY_NAME[VH11_KEY] = "V 외+기괴리역추세 I10 개인반전확인 H11컷"
V_INTERVAL_MIN = 10
V_FIRST_EVAL = "09:50:00"        # 09:20 + W(30분)
V_GAP_HOLD_SEC = 120             # 측정 구간 안에 1분 표본 간격이 이 초를 넘는 공백이 있으면 신호 보류(0=미사용)
V_SLOT_LAG_SEC = 120             # 평가 시각 이후 이 초 안에 표본이 없거나 주문이 막혀 있으면 그 평가는 건너뜀

# ⭐ 2026-10-24 신규: 리포트 2026-10-23 의 나머지 상위 전략 7종. V 와 같은 공용 뼈대(V_VARIANTS)로 돌린다 - 상태 파일/원장/재시도 시각은 전략마다 독립.
#   공통 규칙(리포트): 반대 신호면 청산 후 즉시 반대 진입(갈아타기), 같은 방향이면 유지, 무신호면 유지. 마지막 평가 이후 포지션은 전량청산 시각에 정리.
#   s4p  = #1  S4|60/60/0.60|개인반전      : S4 와 같은 신호(_s4_signal)를 W=60·임계 0.60 으로, 컷 없음(15:19 까지). 첫 평가 09:20+60 = 10:20 → 10:20/11:20/12:20/13:20/14:20.
#   s6   = #13 S6|60/30/0.30|H11컷         : 외국인·기관 중 지수와 더 닮은(|상관|) 쪽이 임계(0.30) 이상이면 리더 → 리더의 I분 증감 방향. 나머지 두 주체(개인 포함) 중 같은 방향 수(1→1배, 2→2배), 0이면 무신호.
#   a2   = #9  A2|I=60                      : 외국인 가속 = (이번 I분 증감) - (직전 I분 증감). 플러스 롱 / 마이너스 인버스 / 0 무신호.
#   a4   = #14 A4|I=5|개인반전확인|H11컷     : 기타법인(잔차 = -(개인+외국인+기관)) 초과흐름 = (최근 I분 증감) - (오늘 누적 ÷ 지난 분 × I). 플러스 롱 / 마이너스 인버스 + 개인반전확인.
#   a7b  = #8  A7b|I=60|H11컷               : 기관 순수 움직임(= 기관 I분 증감 - β × 지수 I분 증감, β 는 지난 날짜로 추정) 추종. 개인반전확인·강도 없음. 이력 없는 첫날은 무신호.
#   a8n  = #7  A8|I=60                      : A8 과 같은 점수(-개인e+외국인e+기관e)이지만 H10 손절/재진입 금지가 없다.
#   a8p  = #15 A8|I=10|개인반전             : 개인 부호를 뒤집은 데이터로 A8 을 I=10 으로 → 점수 = +개인e+외국인e+기관e (β 도 뒤집히므로 e 의 부호만 바뀐다).
#   ※ 2026-10-24 백테스트(daily_backtest_v5_49.py)와 대조 완료: S6 상관 = 최근 W분 구간 안 지수 수준값과 주체 누적값의 피어슨 |상관|(증감 아님, 동률 외국인 우선, 표본 3개 미만/분산 0 제외) /
#     A2 = dl - (g[max(m-I,0)] - g[max(m-2I,0)]) 장 시작에서 자름 / A4 = dl(잔차) - g[m,잔차]/max(m,1)*I / A7b 의 주체 = 기관 / 개인반전확인 = dp!=0 and -sgn(dp)==d /
#     증감이 정확히 0 이면 무신호(유지) / H11컷 = t >= 14:30:00 이면 신규 진입·전환 금지(None=유지) → last_eval 을 14:29:59 로 두어 14:30:00 슬롯을 뺀다.
S4P_KEY = "s4p"
S6_KEY = "s6"
A2_KEY = "a2"
A4_KEY = "a4"
A7B_KEY = "a7b"
A8N_KEY = "a8n"
A8P_KEY = "a8p"
STRATEGY_NAME[S4P_KEY] = "S4 유사도최고 60/60/0.60 개인반전"
STRATEGY_NAME[S6_KEY] = "S6 외기리더+가중 60/30/0.30 H11컷"
STRATEGY_NAME[A2_KEY] = "A2 외국인가속 I60"
STRATEGY_NAME[A4_KEY] = "A4 기타법인잔차 I5 개인반전확인 H11컷"
STRATEGY_NAME[A7B_KEY] = "A7b 기관순수 I60 H11컷"
STRATEGY_NAME[A8N_KEY] = "A8 가격중립3주체 I60 손절없음"
STRATEGY_NAME[A8P_KEY] = "A8 가격중립3주체 I10 개인반전"
# kind: v(외+기 괴리) / s4(_s4_signal) / s6 / a2 / a4 / a7b / a8(_a8_signal, p_sign: 점수의 개인 부호 -1=A8, +1=개인반전)
# h9: 반대 신호 = 청산만(다음 평가에서 재진입). window/threshold: s4·s6 전용 기본값(대시보드 전략별 설정으로 변경 가능).
V_VARIANTS = {
    VH9_KEY:  {"kind": "v",   "interval": 10, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": True,  "short": "V-H9"},    # #3 H9청산
    VH11_KEY: {"kind": "v",   "interval": 10, "first_eval": "09:50:00", "last_eval": "14:29:59", "h9": False, "short": "V-H11"},   # #4 H11컷
    S4P_KEY:  {"kind": "s4",  "interval": 60, "first_eval": "10:20:00", "last_eval": "15:19:00", "h9": False, "short": "S4p",
               "window": 60, "threshold": 0.60},                                                                                 # #1
    S6_KEY:   {"kind": "s6",  "interval": 60, "first_eval": "09:50:00", "last_eval": "14:29:59", "h9": False, "short": "S6",
               "window": 30, "threshold": 0.30},                                                                                 # #13
    A2_KEY:   {"kind": "a2",  "interval": 60, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "A2"},    # #9
    A4_KEY:   {"kind": "a4",  "interval": 5,  "first_eval": "09:50:00", "last_eval": "14:29:59", "h9": False, "short": "A4"},    # #14
    A7B_KEY:  {"kind": "a7b", "interval": 60, "first_eval": "09:50:00", "last_eval": "14:29:59", "h9": False, "short": "A7b"},   # #8
    A8N_KEY:  {"kind": "a8",  "interval": 60, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "A8n", "p_sign": -1},   # #7
    A8P_KEY:  {"kind": "a8",  "interval": 10, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "A8p", "p_sign": 1},    # #15
}
# 일 손실한도는 대시보드 "일일 손실한도"(loss_limit_<키>_krw)로 설정. 기본 0=미사용.

# ⭐ 2026-10-25 신규 9종. "xf" = X 확인 필터(items: (항목, 부호 +1/-1(역)), mode: block 차단 / defend 방어 / boost 증폭 / full 통합). 규칙은 아래 _xf_* 참조.
#   personal_rev=False: S4 의 개인을 뒤집지 않음(리포트 #41 은 이름에 개인반전이 없다). kind a11: _a11_signal.
_XF_S4 = {"kind": "s4", "interval": 60, "first_eval": "10:20:00", "last_eval": "15:19:00", "h9": False, "window": 60, "threshold": 0.60}
_XF_V = {"kind": "v", "interval": 10, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False}
V_VARIANTS.update({
    "xs4a": {**_XF_S4, "short": "S4p+PN증폭", "xf": {"items": (("prog_nonarb", -1),), "mode": "boost"}},
    "xa11": {"kind": "a11", "interval": 60, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "A11+RNG차단",
             "xf": {"items": (("rngpos", 1),), "mode": "block"}},
    "xvb":  {**_XF_V, "short": "V+PN차단", "xf": {"items": (("prog_nonarb", -1),), "mode": "block"}},
    "xvc":  {**_XF_V, "short": "V+PN증폭", "xf": {"items": (("prog_nonarb", -1),), "mode": "boost"}},
    "xs4b": {**_XF_S4, "short": "S4p+SPR통합", "xf": {"items": (("spread", 1),), "mode": "full"}},
    "xs4c": {**_XF_S4, "short": "S4p+OI통합", "xf": {"items": (("fut_oi", 1),), "mode": "full"}},
    "xs4d": {**_XF_S4, "short": "S4+RNG(역)방어", "personal_rev": False, "xf": {"items": (("rngpos", -1),), "mode": "defend"}},
    "xs4e": {**_XF_S4, "short": "S4p+RNG차단", "xf": {"items": (("rngpos", 1),), "mode": "block"}},
    "xvd":  {**_XF_V, "short": "V+PA차단", "xf": {"items": (("prog_arb", -1),), "mode": "block"}},
})
STRATEGY_NAME["xs4a"] = "S4 60/60/0.60 개인반전 X:비차익프로그램(역) 증폭"
STRATEGY_NAME["xa11"] = "A11 최대이상치주체 I60 X:고저위치 차단"
STRATEGY_NAME["xvb"] = "V 외+기괴리역추세 I10 개인반전확인 X:비차익프로그램(역) 차단"
STRATEGY_NAME["xvc"] = "V 외+기괴리역추세 I10 개인반전확인 X:비차익프로그램(역) 증폭"
STRATEGY_NAME["xs4b"] = "S4 60/60/0.60 개인반전 X:호가폭 통합"
STRATEGY_NAME["xs4c"] = "S4 60/60/0.60 개인반전 X:선물미결제약정 통합"
STRATEGY_NAME["xs4d"] = "S4 60/60/0.60 X:고저위치(역) 방어"
STRATEGY_NAME["xs4e"] = "S4 60/60/0.60 개인반전 X:고저위치 차단"
STRATEGY_NAME["xvd"] = "V 외+기괴리역추세 I10 개인반전확인 X:차익프로그램(역) 차단"

# ⭐ 2026-10-29 신규: A2+A4+V 합의 청산형(백테스트 20거래일 최고 조합). 세 전략(A2 I60 / A4 I5 / V I10, 모두 09:50 시작·14:30 컷)의 "유지 방향"을 매분 계산해
#   2개 이상이 같은 방향이면 그 방향 진입(반대 합의가 생기면 반대 진입), 합의가 깨지면(2개 미만) 즉시 청산만 한다. 14:30 이후엔 신호를 반영하지 않고 15:25 전량청산.
V_VARIANTS["a2a4v"] = {"kind": "c3", "interval": 1, "first_eval": "09:50:00", "last_eval": "14:29:59", "h9": False, "short": "A2A4V합의",
                       "subs": (("a2", 60, "09:50:00"), ("a4", 5, "09:50:00"), ("v", 10, "09:50:00")), "min_agree": 2}
STRATEGY_NAME["a2a4v"] = "A2+A4+V 합의(2/3) 청산형"

# ⭐ 2026-10-29 신규: 합의6 (kind=cn). 하위 6종(VH11 / S6 / A2 / A4 / B8b / A11+고저위치차단)의 "유지 방향"(마지막 유효 신호, X필터가 flat 이면 0)으로 투표한다.
#   - 같은 방향이 min_agree(2)개 이상이고 반대보다 많으면 그 방향 진입. 합의가 깨지면(두 방향 모두 2개 미만 등) 즉시 청산만 한다.
#   - confirm=2: 새 목표 방향(또는 재진입)은 2분 연속 같은 방향일 때만 반영(순간 흔들림 방지). 합의 소멸 청산은 즉시.
#   - 매분 평가(09:50~15:19). 하위 전략은 각자의 평가 간격·마지막 평가(H11컷 14:29:59 등)를 따르고, 마지막 평가 이후엔 마지막 방향을 유지한다.
#   - 백테스트(22거래일, 분 단위 재현): 6종 N=2·청산+확인2분 합산 +28.4%, 승률 65.6%(64건), 최악일 -3.36%(10/29). 같은 기간 13종은 +25.3%, 70.4%, -2.36% - 우열은 확정 못 함(가상매매 검증용).
V_VARIANTS["c6"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의6",
                    "subs": ("vh11", "s6", "a2", "a4", "b8b", "xa11"), "min_agree": 2, "confirm": 2, "min_agree_after_loss": 3}   # 2026-10-29: 당일 실현손익이 마이너스면 이후 진입은 3표 이상(백테스트 21거래일: +32.4% → +33.1%, 최악일 -3.33% → -3.01%)
STRATEGY_NAME["c6"] = "합의6 VH11·S6·A2·A4·B8b·A11 합의청산형"
# ⭐ 2026-10-29 신규: 합의13 (kind=cn). c6 과 같은 규칙에 하위 전략을 13종으로 넓힌 비교용(가상매매에서 c6 과 나란히 검증).
#   하위: VH11 / S4p / S6 / A2 / A4 / A7b / A8p / A8(H10손절 포함) / B8b / A10b / S4(60/30/0.50, H11컷) / A7a / A11(고저위치차단).
#   백테스트(22거래일, 분 단위 재현): 합산 +25.3%, 승률 70.4%(54건), 최악일 -2.36%(10/29) - c6(+28.4%, 65.6%, -3.36%)보다 수익은 낮고 승률·최악일은 낫다.
V_VARIANTS["c13"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의13",
                     "subs": ("vh11", "s4p", "s6", "a2", "a4", "a7b", "a8p", "a8", "b8b", "a10b", "s4", "a7a", "xa11"), "min_agree": 2, "confirm": 2}
STRATEGY_NAME["c13"] = "합의13 전략 13종 합의청산형"
# ⭐ 2026-10-30 신규: 합의7(c7) / 합의10(c11) (kind=cn, c6·c13 과 같은 규칙: 2표 이상 진입·합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산).
#   c7  = S6 / A2 / A4 / A7b / A8(H10손절 포함) / A8p / B8b 7종. 23거래일(09-28~10-30) 분 단위 재현: 합산 +35.5%(호가체결 +30.7%), 손실일 5, 최악일 -1.59%.
#         ※ 10/29·10/30 자료를 본 뒤 다시 고른 조합(재적합)이라 표본 밖 검증이 아니다 - 가상매매로 c6/c13 과 나란히 확인할 것.
#   c11 = c13 에서 S4·S4p 를 뺀 11종(VH11 / S6 / A2 / A4 / A7b / A8p / A8 / B8b / A10b / A11; 2026-11-02 A7a 제외로 10종이 됨 - 아래 수치는 11종 기준, 미검증). 같은 기간 합산 +28.6%(호가체결 +25.9%, c13 +25.0%/+23.0%), 손실일 3, 최악일 -0.61%.
#         ※ 개선분의 대부분이 10/29 하루에서 나왔다.
V_VARIANTS["c7"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의7",
                    "subs": ("s6", "a2", "a4", "a7b", "a8", "a8p", "b8b"), "min_agree": 2, "confirm": 2}
STRATEGY_NAME["c7"] = "합의7 S6·A2·A4·A7b·A8·A8p·B8b 합의청산형"
V_VARIANTS["c11"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의10",
                     "subs": ("vh11", "s6", "a2", "a4", "a7b", "a8p", "a8", "b8b", "a10b", "xa11"), "min_agree": 2, "confirm": 2}
STRATEGY_NAME["c11"] = "합의10 c13에서 S4·S4p·A7a 제외 합의청산형"
# ⭐ 2026-10-30 신규: 합의5(c5) (kind=cn). A2 / A4 / A7b / A7a / B8b 5종 (2026-11-02: S6를 A2로 교체 - 교체 후 조합은 백테스트 미검증, 아래 수치는 S6 조합 기준) 중 3표 이상(5종 중 과반), 합의 소멸 즉시 청산, 새 방향 2분 확인.
#   23거래일(09-28~10-30) 분 단위 재현: 합산 +27.2%(호가체결 +24.1%), 상승일 8/8·하락일 12/15 수익, 손실일 2, 최악일 -2.41%(10/30). 2표로 하면 호가체결 손실일 5·상승일 6/8, 4표는 수익이 절반(+14.4%).
#   ※ 21거래일에 맞춰 고른 조합이라 새 이틀(10/29·10/30)은 -2.6%로 c7·c11 보다 나빴다 - 가상매매 검증용. 표 수/확인 시간은 대시보드 '고정값 설정'(c5.min_agree 등)에서 바꿀 수 있다.
V_VARIANTS["c5"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의5",
                    "subs": ("a2", "a4", "a7b", "a7a", "b8b"), "min_agree": 3, "confirm": 2}
STRATEGY_NAME["c5"] = "합의5 A2·A4·A7b·A7a·B8b 합의청산형"
# ⭐ 2026-11-02 신규: 합의 수익극대화(cmax) / 합의 손실최소화(cmin) (kind=cn, c5 와 같은 규칙: 합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산).
#   cmax = A2 / A4 / A7b / A8 / B8b 5종 중 2표 이상(수익극대화 조합). cmin = A4 / A7b / A11 / B8b 4종 중 3표 이상(손실최소화 조합). 표 수/확인 시간은 대시보드 '고정값 설정'(cmax.min_agree 등)에서 바꿀 수 있다.
#   ※ 사용자가 지정한 조합이며 이 코드 안에서 백테스트로 검증하지 않았다 - 가상매매로 확인할 것.
V_VARIANTS["cmax"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의수익극대",
                      "subs": ("a2", "a4", "a7b", "a8", "b8b"), "min_agree": 2, "confirm": 2}
STRATEGY_NAME["cmax"] = "합의수익극대 A2·A4·A7b·A8·B8b 합의청산형"
V_VARIANTS["cmin"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "합의손실최소",
                      "subs": ("a4", "a7b", "xa11", "b8b"), "min_agree": 3, "confirm": 2}
STRATEGY_NAME["cmin"] = "합의손실최소 A4·A7b·A11·B8b 합의청산형"
# ⭐ 2026-11-08 신규: CB3 동적 합의(리포트 cons-split v1.13.34~43). 매 거래일 직전까지의 하위 전략 손익으로 상승 전용 2 + 하락 전용 2 + 양쪽 2 = 6종을 다시 고르고 3표 이상이면 진입한다(합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19).
#   선정 규칙(RB_CB3_POOL 13종 후보): 상승/하락 분류 = 시가 대비 종가(리포트 --cb3-cls open), 상승·하락 각 3일 미만이면 선정 없음(그날은 무포지션).
#   양쪽 2종 = 상승-전반·상승-후반·하락-전반·하락-후반 손익이 모두 + 이고 상승·하락 노출보정초과가 모두 + 인 전략 중 min(상승 누적, 하락 누적) 상위(부족하면 필터 없이 채움). 상승 전용 = 상승 누적 - max(하락 누적, 0) 상위 2, 하락 전용 = 하락 누적 - max(상승 누적, 0) 상위 2.
#   롱 요구: 롱 진입은 하락 전용 2종 중 1종 이상이 롱일 때만(지수가 시가 위인 분은 면제). 쿨다운 없음(0분).
#   선정은 장 마감 후 리포트 기준 통계 갱신(_rb_refresh)이 strategy_report_stats.json 의 cb3next 에 저장하고, 장중에는 그 파일의 직전 거래일까지 선정만 읽는다. 선정이 없으면 무포지션.
V_VARIANTS["cb3"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "CB3동적합의",
                     "subs": ("a8p", "a7b", "xa11", "s4", "a4", "a2"), "min_agree": 3, "confirm": 2, "dyn": "cb3", "long_req": True, "lr_exempt": True}
STRATEGY_NAME["cb3"] = "CB3 동적합의 매일 재선정 상승전용2+하락전용2+양쪽2 3표"
# ⭐ 2026-11-13 신규: SW 10시 스위치(기본) - 리포트 cons_split_backtest v1.13.53~57 의 "SW 10시 스위치(기본)". 두 개의 독립 원장(레그)로 돌린다.
#   판정(하루 1회, 결과를 본 뒤 바꾸지 않는 고정 규칙): 10:00 이하 마지막 유효 지수가 시가(첫 유효 지수) 이상이면 상승, 아니면 하락. |10시 괴리| < SW_DEAD_PCT(0.3%) 이거나 판정 불가면 데드존.
#   상승 판정 = C7 레그 + A7b 레그 50:50 / 하락 판정 = C7 레그 + A8p 레그 50:50 / 데드존 = C7 레그만(전액, 수량 2배).
#   swc = C7 레그(합의7: 10:00 부터 평가, 2표·2분 확인·합의 소멸 즉시 청산) / swx = 전환 레그(상승이면 A7b, 하락이면 A8p 의 "유지 방향"을 10:00 에 넘겨받고 이후 변경만 따름, 합의·확인 없음).
#   각 레그는 별도 체크박스(mode)로 따로 켜고 끈다.
#   수량: 레그 수량 = 각 전략 키(swc/swx)의 실매매 수량 설정값(일괄/개별). 백테스트의 50:50 은 "고정수량의 절반씩"이므로 각 레그 수량을 원하는 총수량의 절반으로 잡는다(데드존의 C7 단독은 레그 수량 x2).
#   ※ 확장 변형(삼각 스위치·09:50 전환·정수 주수 floor1/round1)은 넣지 않았다(기본 SW 만). 위험관리: C7 레그는 설정값대로 적용(합산 한도 제외), A7b/A8p 단독 레그는 미적용(SW_RISK_EXEMPT_KEYS, 리포트 본표 기준).
SW_JUDGE_TIME = "10:00:00"
SW_DEAD_PCT = 0.3
V_VARIANTS["swc"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-C7레그",
                     "subs": ("s6", "a2", "a4", "a7b", "a8", "a8p", "b8b"), "min_agree": 2, "confirm": 2, "dyn": "swc"}
STRATEGY_NAME["swc"] = "SW 10시 스위치 C7 레그(합의7, 10:00~)"
V_VARIANTS["swx"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-C7교체전환레그",
                     "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swx"}
STRATEGY_NAME["swx"] = "SW C7 교체 전환 레그(상승 A7b / 하락 A8p)"
# ⭐ 2026-11-17 신규: 조합 1위(cc1) = 리포트 종합 순위 조합 1위(a7a·a2_45·xa11·s6·a4_10 2표/5종). c7 과 같은 규칙(2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산).
#   ※ 35거래일 표본에서 사후에 고른 조합(선택 편향)이다 - 리포트도 새 거래일 20일 이상 전에는 실매매 교체 근거로 쓰지 말라고 했으므로 가상매매로 먼저 검증할 것.
V_VARIANTS["cc1"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "5종1위",
                     "subs": CC1_SUBS, "min_agree": CC1_NEED, "confirm": 2, "ramp": CC1_RAMP, "ramp_on": True}
STRATEGY_NAME["cc1"] = "5종1위 A7a·A2(I45)·A11·S6·A4(I10) 합의청산형"
# ⭐ 2026-11-17 신규: SW 조합1위 교체(sw1c/sw1x) = SW 10시 스위치에서 C7 레그를 조합 1위로 바꾼 전략(리포트 v1.13.72 "SW 레그 대체 검토" 교체 전략). 판정·전환 레그는 기본 SW 와 같다.
V_VARIANTS["sw1c"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-5종1위레그",
                      "subs": CC1_SUBS, "min_agree": CC1_NEED, "confirm": 2, "dyn": "swc"}
STRATEGY_NAME["sw1c"] = "SW 10시 스위치 5종1위 레그(C7 대신 5종1위, 10:00~)"
V_VARIANTS["sw1x"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW5종1위-전환레그",
                      "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swx"}
STRATEGY_NAME["sw1x"] = "SW 5종1위 교체 전환 레그(상승 A7b / 하락 A8p)"
# ⭐ 2026-11-17 신규: 조합 2위(cc2) = 리포트 종합 순위 조합 2위(a2_45·a10b_5_2·xa11·s6_60_60_30·a4_60·s6·a4_10 3표/7종). c7 과 같은 규칙(합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산).
#   ※ 35거래일 표본에서 사후에 고른 조합(선택 편향)이다 - 리포트도 새 거래일 20일 이상 전에는 실매매 교체 근거로 쓰지 말라고 했으므로 가상매매로 먼저 검증할 것.
V_VARIANTS["cc2"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "5종2위",
                     "subs": CC2_SUBS, "min_agree": CC2_NEED, "confirm": 2}
STRATEGY_NAME["cc2"] = "5종2위 A2(I45)·A10b(I5·2표)·A11·S6(60/60/0.30)·A4(I60)·S6·A4(I10) 합의청산형"
# ⭐ 2026-11-18 신규: 조합 3(cc3) = 리포트 cons-split v1.13.73 종합 순위 조합 1위(a2_45·xa11·s6_60_60_30 2표/3종). c7 과 같은 규칙(2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산).
#   ※ 35거래일 표본에서 사후에 고른 조합(리포트 p(전수 보정) 0.445)이라 새 거래일 20일 이상 쌓이기 전에는 가상매매로 먼저 검증할 것. 기본값은 꺼짐이다.
V_VARIANTS["cc3"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "3종1위",
                     "subs": CC3_SUBS, "min_agree": CC3_NEED, "confirm": 2, "ramp": CC3_RAMP, "ramp_on": True}
STRATEGY_NAME["cc3"] = "3종1위 A2(I45)·A11·S6(60/60/0.30) 합의청산형"
# ⭐ 2026-11-19 신규: 조합 순위 5종 1위(top5) / 4종 1위(top4) (kind=cn, c7 과 같은 규칙: 합의 소멸 즉시 청산·새 방향 2분 확인·매분 평가 09:50~15:19, 15:25 전량청산). 기본값은 꺼짐(가상매매).
V_VARIANTS["top4"] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "4종1위",
                      "subs": TOP4_SUBS, "min_agree": TOP4_NEED, "confirm": 2, "ramp": TOP4_RAMP, "ramp_on": True}
STRATEGY_NAME["top4"] = "4종1위 A11·S6·A2(I45)·A4(I10) 합의청산형"

# ⭐ 2026-11-20 신규: 개인 반대매매(pcf) - 직전 sig_window분 개인 누적 순매수가 늘면 인버스, 줄면 KODEX200 (개인 수급의 반대 방향). 전략번호 1번(기본).
#   평가: 09:50~15:19 에 10분마다(interval). 반대 신호면 청산 후 즉시 반대 진입, 같은 방향/무신호면 유지. 15:25 전량청산은 기존 로직.
#   상관 필터: 직전 corr_window분의 1분 격자(지수 수준 vs 개인 누적 순매수)의 피어슨 상관계수가 corr_max(기본 0) 초과면 "개인·지수 동행" →
#     신규 진입·반대 전환 모두 중지하고 기존 포지션은 그대로 유지한다(신호 없음 = 유지). 0 이하면 기본 신호로 재개. 상관 계산 불가(표본 3개 미만/분산 0)도 안전하게 중지.
#   최소 보유 min_hold_min(기본 30분): 진입 슬롯부터 이 시간 안에는 반대 신호로의 갈아타기를 보류한다(0=끔).
#   일 손실한도: loss_on(on/off) 이고 당일 실현손익 <= -(1회 진입금액 x loss_limit_pct%) 이면 신규 진입 중지(청산만 허용). 1.5% = 150bp.
#   ※ 필드 이름에 window/threshold 를 쓰지 않는다(전략별 파라미터 연동 코드가 "window" 키를 s4/s6 전용으로 본다).
#   지수 모멘텀 일치(mom_match, 2026-11-20): 개인 반대 신호가 지수 직전 mom_window분(0=sig_window) 등락 방향과 같을 때만 진입·전환, 다르면 무신호(보유 유지). 상관 필터와 함께 적용.
PCF_KEY = "pcf"
V_VARIANTS[PCF_KEY] = {"kind": "pcf", "interval": 10, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False, "short": "개인지수",
                       "sig_window": 30, "corr_window": 30, "corr_max": 0.0, "min_hold_min": 30, "loss_on": True, "loss_limit_pct": 1.5,
                       "mom_match": True, "mom_window": 0}
STRATEGY_NAME[PCF_KEY] = "개인지수 직전30분 개인수급 반대 + 지수상관>0 중지"

# ⭐ 2026-11-21 신규: 개인 반대매매 앙상블 3종(pce / pcs / pcw) - 리포트(cons_split v1.13.83) "개인 반대매매" 장의 앙상블 / 앙상블+중지 / 앙상블+비례를 실매매로 옮긴 것.
#   설정 9개 = 개인 수급 관찰 W(grid_w) x 지수-개인 상관 관찰 L(grid_l). 각 설정은 pcf 와 같은 신호(직전 W분 개인 순매수 증가→인버스 / 감소→KODEX200)를 10분마다(09:50~15:19) 평가하고,
#   신호가 없으면 직전 포지션을 유지한다. 순노출 E = 9설정 (포지션 x 비중)의 평균. 실제 매매는 E>0 → KODEX200 / E<0 → 인버스, 수량 = 고정수량 x |E|(반올림, 1주 미만이면 무보유).
#   pce(앙상블)      : 상관 필터 없음, 비중 1. 리포트의 "앙상블".
#   pcs(앙상블+중지) : 각 설정에서 직전 L분 상관 > corr_max(0)(또는 계산 불가)면 신규 진입·전환 중지(보유 유지). 리포트의 "앙상블+중지".
#   pcw(앙상블+비례) : 진입·전환 시점의 비중 = clip(-상관, 0, 1)(보유 중 고정, 상관 계산 불가면 0). 리포트의 "앙상블+비례".
#   9설정의 현재 포지션은 그날 표본 이력으로 09:50 슬롯부터 다시 계산(재시작해도 같은 값)하므로 별도 상태 파일이 필요 없다.
#   수량 조절: 순노출이 바뀌면 같은 방향 안에서도 목표 수량과 원장 보유 수량 차이가 max(1주, 고정수량 x rebal_min_frac) 이상일 때 부분 청산/추가 매수로 맞춘다. 추가 매수는 일 손실한도(% 한도·원 한도·전체 한도)에 걸리면 하지 않는다(축소·청산은 허용).
#   ※ 리포트 단일(W45·L30·중지 없음)과 달리 pcf 의 최소 보유·지수 모멘텀 일치는 쓰지 않는다(mom_match 기본 꺼짐). 일 손실한도 1.5%(on/off)는 안전선으로 켜 둔다 - 리포트에는 없는 규칙이므로 리포트 수치와 정확히 같지 않을 수 있다.
#   ※ 36일 표본에서 사후에 고른 조합 + 11/06 자료 결함일 + 수수료·호가 미반영이므로 가상매매로 새 거래일 20일 이상 확인한 뒤 실매매로 전환할 것(기본값은 꺼짐).
PCE_KEYS = ("pce", "pcs", "pcw")
_PCE_BASE = {"kind": "pce", "interval": 10, "first_eval": "09:50:00", "last_eval": "15:19:00", "h9": False,
             "grid_w": (30, 45, 60), "grid_l": (20, 30, 45), "corr_max": 0.0, "mom_match": False, "mom_window": 0,
             "loss_on": True, "loss_limit_pct": 1.5, "rebal_min_frac": 0.10,
             "hold_min": 0}                    # ⭐ 2026-11-22: 설정별 최소 보유(분, 0=끔). pce/pcs/pcw 는 종전 동작(끔) 유지, pcm/pcn/pc8 은 30(아래)
V_VARIANTS["pce"] = {**_PCE_BASE, "short": "개반/3구간", "pce_mode": "base"}
V_VARIANTS["pcs"] = {**_PCE_BASE, "short": "앙상블+중지", "pce_mode": "stop"}
V_VARIANTS["pcw"] = {**_PCE_BASE, "short": "앙상블+비례", "pce_mode": "prop"}
STRATEGY_NAME["pce"] = "개반/3구간 (개인반대 앙상블 W30·45·60 x L20·30·45 9설정 평균)"
STRATEGY_NAME["pcs"] = "개인반대 앙상블+중지 9설정 평균, 설정별 상관>0 중지"
STRATEGY_NAME["pcw"] = "개인반대 앙상블+비례 9설정 평균, 비중 clip(-상관,0,1)"

# ⭐ 2026-11-21(2) 신규: 개인 반대매매 개선 후보 3종(pcm / pcn / pc8) - 리포트(cons_split v1.13.84) "개인 반대매매 개선 후보 점검 - 순손익 기준" 장의 후보를 실매매로 옮긴 것.
#   pcm(앙상블+일치)       : 개인 수급 관찰 W 30·45·60분 3설정. 각 설정은 pcf 와 같은 신호(직전 W분 개인 순매수 증가→인버스 / 감소→KODEX200)이되, 개인 반대 방향이 지수 직전 W분 등락 방향과 같을 때만 진입·전환(다르면 보유 유지).
#                            순노출 = 3설정 포지션의 평균, 수량 = 고정수량 x |순노출|(순노출이 바뀌면 같은 방향 안에서도 부분 청산/추가 매수). 상관 필터 없음.
#   pcn(앙상블+일치+중지)  : pcm 에 '설정별 직전 corr_window(30)분 지수·개인 상관 > 0(또는 계산 불가)이면 그 설정의 신규 진입·전환 중지(보유 유지)'를 더한 것.
#   pc8(8창 앙상블+일치)   : pcm 의 창을 8개(30·40·45·50·55·60·65·70)로 늘린 것. 리포트의 "8개 앙상블" 창 값이 코드에 없어 이 값으로 정했다(리포트 PC_IMP_ENS8 과 다르면 grid_w 를 맞출 것).
#   세 전략 모두 평가 09:50~15:19 10분마다 / 15:25 전량청산 / 일 손실한도 1.5%(on/off)는 기존 앙상블(pce/pcs/pcw)과 같다. 기존 앙상블 3종은 v1.13.83 후보 그대로 두어 비교군으로 쓴다(일치 필터 없음).
#   ※ 일 손실한도 1.5% 는 리포트에 없는 안전선이라 리포트 순손익과 정확히 같지 않을 수 있다. 리포트 사전등록 통과 기준(새 20거래일): 순손익 >= 현행 / MDD 크기 <= 현행 / 롱·인버스 건당 순손익 각각 > 0.
#   ※ 38거래일(하락장) 표본에서 사후에 고른 조합이라 가상매매로 새 거래일 20일 이상 확인한 뒤 실매매로 전환할 것(기본값은 꺼짐).
PCM_KEYS = ("pcm", "pcn", "pc8")
_PCM_BASE = {**_PCE_BASE, "grid_w": (30, 45, 60), "grid_l": (30,), "mom_match": True, "mom_window": 0, "hold_min": 30}   # hold_min 30: 리포트 v1.13.84 앙상블 후보와 같은 규칙
V_VARIANTS["pcm"] = {**_PCM_BASE, "short": "앙상블+일치", "pce_mode": "base"}
V_VARIANTS["pcn"] = {**_PCM_BASE, "short": "앙상블+일치+중지", "pce_mode": "stop"}
V_VARIANTS["pc8"] = {**_PCM_BASE, "short": "8창앙상블+일치", "pce_mode": "base", "grid_w": (30, 40, 45, 50, 55, 60, 65, 70)}
STRATEGY_NAME["pcm"] = "개인반대 앙상블 W30·45·60 + 지수 모멘텀 일치"
STRATEGY_NAME["pcn"] = "개인반대 앙상블 W30·45·60 + 일치 + 설정별 상관>0 중지"
STRATEGY_NAME["pc8"] = "개인반대 8창 앙상블 W30~70 + 지수 모멘텀 일치"

# ⭐ 2026-11-17 신규: SW 5종2위 교체(sw2c/sw2x) = SW 10시 스위치에서 C7 레그를 조합 2위로 바꾼 전략(리포트 v1.13.72 "SW 레그 대체 검토" 교체 전략). 판정·전환 레그는 기본 SW 와 같다.
V_VARIANTS["sw2c"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-5종2위레그",
                      "subs": CC2_SUBS, "min_agree": CC2_NEED, "confirm": 2, "dyn": "swc"}
STRATEGY_NAME["sw2c"] = "SW 10시 스위치 5종2위 레그(C7 대신 5종2위, 10:00~)"
V_VARIANTS["sw2x"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW5종2위-전환레그",
                      "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swx"}
STRATEGY_NAME["sw2x"] = "SW 5종2위 교체 전환 레그(상승 A7b / 하락 A8p)"
# ⭐ 2026-11-18 신규: SW 조합3 교체(sw3c/sw3x) = SW 10시 스위치에서 C7 레그를 조합3(cc3 = v1.13.73 종합 순위 조합 1위 a2_45·xa11·s6_60_60_30, 2표/3종)으로 바꾼 전략. 리포트 v1.13.73 대체 검토: 위험관리 적용 시 총손익 77,890(-28,514)·MDD -6,580(+7,789) = 절충, 새 거래일 20일 이상 전 가상매매 검증용. 판정·전환 레그는 기본 SW 와 같다.
V_VARIANTS["sw3c"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-3종1위레그",
                      "subs": CC3_SUBS, "min_agree": CC3_NEED, "confirm": 2, "dyn": "swc"}
STRATEGY_NAME["sw3c"] = "SW 10시 스위치 3종1위 레그(C7 대신 3종1위, 10:00~)"
V_VARIANTS["sw3x"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW3종1위-전환레그",
                      "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swx"}
STRATEGY_NAME["sw3x"] = "SW 3종1위 교체 전환 레그(상승 A7b / 하락 A8p)"
# ⭐ 2026-11-23 신규: SW 4종1위 교체(sw4c/sw4x) = SW 10시 스위치에서 C7 레그를 4종1위(top4 = xa11·s6·a2_45·a4_10, 2표/4종)로 바꾼 전략. 5종1위(sw1c/sw1x)·3종1위(sw3c/sw3x)와 같은 구성이며 판정·전환 레그는 기본 SW 와 같다.
V_VARIANTS["sw4c"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW-4종1위레그",
                      "subs": TOP4_SUBS, "min_agree": TOP4_NEED, "confirm": 2, "dyn": "swc"}
STRATEGY_NAME["sw4c"] = "SW 10시 스위치 4종1위 레그(C7 대신 4종1위, 10:00~)"
V_VARIANTS["sw4x"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False, "short": "SW4종1위-전환레그",
                      "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swx"}
STRATEGY_NAME["sw4x"] = "SW 4종1위 교체 전환 레그(상승 A7b / 하락 A8p)"

# ⭐ 2026-11-14 신규: SW 변형 레그 생성(상세는 위 SWV_DEFS 주석). 레그 수량 = 각 키의 실매매 수량 설정값(원하는 총수량의 절반 권장, 단독 레그는 x2, 09:50 풀 비중은 x2).
for _sn, _sl, _sh, _sd in SWV_DEFS:
    if _sn not in SWV_X_ONLY:
        V_VARIANTS[f"sw{_sn}c"] = {"kind": "cn", "interval": 1, "first_eval": ("09:50:00" if _sh else SW_JUDGE_TIME), "last_eval": "15:19:00", "h9": False,
                                  "short": f"SW{_sl}-C7", "subs": SWV_C7_SUBS, "min_agree": 2, "confirm": 2, "dyn": "swv", "swv": _sn, "leg": "c", "hand": _sh}
        STRATEGY_NAME[f"sw{_sn}c"] = f"SW {_sl} C7 레그" + (" (09:50 풀 비중→10:00 절반)" if _sh else " (10:00~)")
    V_VARIANTS[f"sw{_sn}x"] = {"kind": "cn", "interval": 1, "first_eval": SW_JUDGE_TIME, "last_eval": "15:19:00", "h9": False,
                              "short": f"SW{_sl}-전환", "subs": ("a7b", "a8p"), "min_agree": 1, "confirm": 1, "dyn": "swv", "swv": _sn, "leg": "x", "hand": _sh}
    STRATEGY_NAME[f"sw{_sn}x"] = f"SW {_sl} 전환 레그" + (" (C7 미포함 단독)" if _sn in SWV_X_ONLY else " (A7b/A8p)")
V_VARIANTS[SWV_PRE_KEY] = {"kind": "cn", "interval": 1, "first_eval": "09:50:00", "last_eval": "10:10:00", "h9": False, "short": "SW사전C7",
                           "subs": SWV_C7_SUBS, "min_agree": 2, "confirm": 2, "dyn": "swv", "swv": "pre", "leg": "c", "hand": False}
STRATEGY_NAME[SWV_PRE_KEY] = "SW 사전C7 (09:50 C7 풀 비중 진입 → 10:00 전량 청산)"
STRATEGY_NAME["swpgc"] = "SW PC게이트 C7 레그 (10:00~, 충돌일 비중 축소)"
STRATEGY_NAME["swpghc"] = "SW PC게이트+전환 C7 레그 (09:50 풀 비중→10:00 판정, 충돌일 비중 축소)"
# ⭐ 2026-10-31 신규: 합의 분산 3종(m7 / m11 / m5). c7 / c11 / c5 의 합의 규칙(하위 전략·표 수·확인 2분·합의 소멸 즉시 청산·매분 평가 09:50~15:19·15:25 전량청산)을 그대로 쓰고,
#   23거래일 백테스트로 고른 "최적 매매방법"의 보조 규칙을 얹는다. 세 전략은 원장이 따로이고 수량은 각각 고정수량의 1/3(qty_mult)이라 합치면 고정수량 1회분이 된다(균등 분산).
#   - 청산 필터(보유 중 매분, 지수 = 표본의 idx):
#       ① 고점/저점 이격: 진입 표본부터의 지수 고점(롱) 대비 peak_dd_pct(1.5%) 하락, 또는 저점(인버스) 대비 1.5% 상승이면 청산. 진입할 때마다 고점·저점은 새로 잡는다.
#       ② 역모멘텀: 최근 rev_mom_min(20)분 지수 변화가 포지션 반대 방향으로 rev_mom_pct(1.25%) 이상이면 청산.
#   - 재진입: 필터로 청산한 방향은 cooldown_min(10)분이 지나야 다시 진입한다(합의 신호가 같은 방향이어도 그때 재진입). 반대 방향 합의는 대기 없이 바로 진입하고, 합의가 사라지면 대기도 해제된다. 합의 소멸 청산에는 대기가 없다.
#   - 당일 손실한도: 전략별 당일 실현손익이 -loss_limit_pct(2%) 이하면 그날 신규 진입 중지(청산만 허용). 기준 = 그 전략의 1회 진입금액(고정수량 x 1/3 x 현재가). 가상매매에도 적용한다.
#   ※ 23거래일 백테스트에서 이 한도는 한 번도 작동하지 않았고, -0.5~-1.0%로 조이면 회복 기회를 놓쳐 성과가 나빠졌다(극단 상황 방지용 안전선).
_CX_RULES = {"cx": True, "peak_dd_pct": 1.5, "rev_mom_pct": 1.25, "rev_mom_min": 20, "cooldown_min": 10, "loss_limit_pct": 2.0, "qty_mult": 1.0 / 3.0}
for _src, _dst, _sh, _nm in (("c7", "m7", "분산7", "분산7 합의7+고점이격·역모멘텀 청산 / 재진입10분 / 손실-2% / 1/3비중"),
                             ("c11", "m11", "분산11", "분산11 합의10+고점이격·역모멘텀 청산 / 재진입10분 / 손실-2% / 1/3비중"),
                             ("c5", "m5", "분산5", "분산5 합의5+고점이격·역모멘텀 청산 / 재진입10분 / 손실-2% / 1/3비중")):
    V_VARIANTS[_dst] = {**V_VARIANTS[_src], "short": _sh, **_CX_RULES}
    STRATEGY_NAME[_dst] = _nm

for _vk, _vs in V_VARIANTS.items():       # ⭐ 2026-10-25: 튜닝 레지스트리가 전략별 dict 를 이름으로 찾을 수 있게 별칭을 둔다(같은 객체)
    globals()["V_VARIANTS_" + _vk] = _vs
# 요약표/원장 표시 순서 = 계열별(대표가 각 계열 첫 번째). STRATEGY_KEYS 와 같은 키 집합.
ALL_LEDGER_KEYS = ("s15a", "s15b", "s15c", "s15d", "s15m", "amom", "pcm", "pcn", "pc8", "pce", "pcs", "pcw", "pcf", "top4", "personal", "foreign", "institution", "pair", "similarity_top", "vh9", "vh11", "personal_rev", "xvb", "xvc", "xvd", "a2a4v", "c6", "c13", "c7", "c11", "c5", "cmax", "cmin", "cc1", "cc2", "cc3", "cb3", "swc", "swx", "sw1c", "sw1x", "sw2c", "sw2x", "sw3c", "sw3x", "sw4c", "sw4x", *SWV_ALL_KEYS, "m7", "m11", "m5", "s4p", "s4", "s6", "xs4a", "xs4b", "xs4c", "xs4d", "xs4e", "consensus", "a10b", "b8b", "xa11", "a7a", "a2", "a4", "a7b", "a8", "a8n", "a8p", "idx_momentum", "s5u", "xadd")
assert set(ALL_LEDGER_KEYS) == set(STRATEGY_KEYS) | {CONSENSUS_KEY, PAIR_KEY, SIMILARITY_KEY, IDX_MOMENTUM_KEY, S5U_KEY, B8B_KEY, A10B_KEY, S4_KEY, S4P_KEY, S6_KEY, A2_KEY, A4_KEY, A7A_KEY, A7B_KEY, A8_KEY, A8N_KEY, A8P_KEY, VH9_KEY, VH11_KEY} | set(XF_KEYS) | {"xadd", AMOM_KEY} | set(S15_LEG_KEYS) and len(ALL_LEDGER_KEYS) == 72 + len(SWV_ALL_KEYS)
XADD_KEY = "xadd"
STRATEGY_NAME[XADD_KEY] = "추가전략 KODEX200+인버스 동액 보유(각 +2% 발동 시 수익쪽 30%→손실쪽 이동, 종가 전량청산)"   # ⭐ 2026-12-05: 7·12·15·21 검증 프롬프트의 추가전략(옵션 기본 OFF)
DASHBOARD_STRATEGY_SETTINGS_URL = DASHBOARD_BASE_URL + "/api/strategy_settings"
STRATEGY_SETTINGS_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "strategy_settings_local_cache.json"
)
_strategy_settings_cache = {"value": None, "ts": 0.0}
STRATEGY_SETTINGS_CACHE_TTL_SEC = 30


# ⭐ 일일 손실한도(원) - 대시보드에서 수기 입력(전략 설정에 함께 저장). 기본값은 종전 하드코딩 값과 같다.
#   strategy: 개별/다수결/2개조합/유사도/지수반등(전략별 당일 손익이 -한도 이하면 그 전략 신규매매 중지)
#   b8b / a10b: 각 전략 당일 손익(실현+평가)이 -한도 이하면 신규 진입만 중지(청산은 허용). 0=미사용
#   total: 모든 실매매 전략의 당일 손익 합계(실현+평가)가 -한도 이하면 전 전략 신규 진입 중지(청산은 허용). 0=미사용 (_total_loss_hit)
LOSS_LIMIT_DEFAULTS_KRW = {"total": 0, "strategy": 0, "s5u": 0, "b8b": 15_000, "a10b": 0, "s4": 0, "s4p": 0, "s6": 0, "a2": 0, "a4": 0, "a7a": 0, "a7b": 0,
                           "a8": 0, "a8n": 0, "a8p": 0, "vh9": 0, "vh11": 0, **{_xk: 0 for _xk in XF_KEYS}}
LOSS_LIMIT_KINDS = tuple(LOSS_LIMIT_DEFAULTS_KRW)          # _loss_limit_real 의 limits 튜플 순서
LOSS_LIMIT_MAX_KRW = 100_000_000


def _valid_loss_limit(v):
    """0 이상 1억 이하의 유한한 정수(원)면 int, 아니면 None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > LOSS_LIMIT_MAX_KRW or v != int(v):
            return None
    except (OverflowError, ValueError):
        return None
    return int(v)


# ---------------------------------------------------------------
# ⭐ 2026-11-05 신규: 익절(Take-Profit) 설정.
#   전략별 포지션의 평가수익률(평균단가·수수료 반영, _position_unrealized 기준)이 설정 %에 도달하면
#   그 전략의 해당 포지션을 전량 청산한다(체결 확인은 _b8b_close 와 같은 경로). 0 = 익절 안 함.
#   설정 구조(전략 설정 "take_profit"):
#     global_pct   : 전체(일괄) 익절 % - 개별값이 없는 모든 전략이 따른다
#     per_strategy : {전략키: %} - 개별 익절 % (0 = 그 전략만 익절 안 함, 키가 없으면 전체값을 따름)
#   대시보드 "전체 적용"은 global_pct 를 저장하고 per_strategy 를 비운다(매매 고정수량 일괄 적용과 같은 방식).
#   익절로 청산한 (전략, 방향)은 당일 같은 방향 재진입을 막는다(TAKE_PROFIT_BLOCK_SAME_DIR, 반대 방향 진입은 허용).
#   실매매 원장만 대상이다(가상매매/측정만 전략은 제외).
# ---------------------------------------------------------------
TAKE_PROFIT_MAX_PCT = 30.0
TAKE_PROFIT_CHECK_SEC = 3.0               # 익절 점검 주기(초) - 보유 중인 전략이 있을 때만 현재가를 조회한다
TAKE_PROFIT_BLOCK_SAME_DIR = True         # 익절 청산 후 같은 방향 당일 재진입 차단(False면 다음 평가에서 바로 재진입 가능)
TAKE_PROFIT_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "take_profit_state.json")


def _valid_tp_pct(v):
    """0 이상 TAKE_PROFIT_MAX_PCT 이하의 유한한 숫자면 float(소수 둘째 자리), 아니면 None. 0 = 익절 안 함."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > TAKE_PROFIT_MAX_PCT:
            return None
    except (OverflowError, ValueError):
        return None
    return round(float(v), 2)


def _default_take_profit() -> dict:
    return {"global_pct": 0.0, "per_strategy": {}}


def _sanitize_take_profit(raw) -> dict:
    """알 수 없는 전략키/범위 밖 값은 버리고 항상 유효한 {"global_pct", "per_strategy"} 를 돌려준다."""
    out = _default_take_profit()
    if not isinstance(raw, dict):
        return out
    g = _valid_tp_pct(raw.get("global_pct"))
    if g is not None:
        out["global_pct"] = g
    per = raw.get("per_strategy")
    if isinstance(per, dict):
        for k in ALL_LEDGER_KEYS:                      # 표준 순서, 미지 키 제거
            if k in per:
                v = _valid_tp_pct(per[k])
                if v is not None:
                    out["per_strategy"][k] = v
    return out

# ---------------------------------------------------------------
# ⭐ 2026-11-11 신규: 위험관리(Risk Guard) 설정 - 전략별 / 전체 각각 설정한다. 합의 리포트 v1.13.45 의 "합의 위험 관리"를 실매매 전 전략에 적용할 수 있게 한 것.
#   ① 한도 loss_pct   : 그 전략의 당일 손익(실현+평가)이 -(1회 진입금액 x loss_pct%) 이하이면 보유 포지션을 청산하고 오늘은 신규 진입을 중지한다. 0 = 미사용.
#                       1회 진입금액 = 그 전략의 고정수량(전략별 개별 수량이 있으면 그 값, 없으면 일괄 수량) x KODEX200 현재가(리포트 기준: KODEX200 3주 금액).
#   ② 재진입금지 reentry_min : 손실로 청산(청산 실현손익 < 0)한 뒤 같은 방향(KODEX200/인버스) 재진입을 reentry_min 분 동안 막는다. 반대 방향 진입은 허용. 0 = 미사용.
#   ③ 합산한도 combined_pct : "합산 포함" 전략들의 당일 손익 합계가 -(일괄 고정수량 x KODEX200 현재가 x combined_pct%) 이하이면 포함 전략 전부 청산 + 오늘 신규 진입 중지. 0 = 미사용. (전체 설정만 있고, 전략별로는 합산 포함 여부만 고른다)
#   ④ 연속 손실 청산 종료 streak_n : 한 전략이 손실로 연속 streak_n 번 청산(한 번의 진입~전량 청산 단위)하면 그 전략은 당일 종료(신규 진입 중지). 이익 청산이 나오면 횟수 초기화. 0 = 미사용. (리포트 기준 2회)
#   ⑤ 진입 후 최소 보유 min_hold_min : 진입 후 min_hold_min 분 안에는 '합의 소멸' 청산을 보류한다(합의 전략 한정, 필터 청산·한도·익절·15:25 전량청산·반대 방향 전환은 보류하지 않음). 0 = 미사용(꺼짐).
#   설정 구조(전략 설정 "risk_guard"):
#     global       : {"loss_pct", "reentry_min", "combined_pct", "streak_n", "min_hold_min"} - 전체(일괄) 값. 개별값이 없는 전략은 모두 이 값을 따른다.
#     per_strategy : {전략키: {"loss_pct"?, "reentry_min"?, "streak_n"?, "min_hold_min"?, "combined"?}} - 필드별 개별값(없는 필드 = 전체값을 따름, 0 = 그 전략만 끔, combined=False = 합산에서 제외)
#   대시보드 "전체 적용"은 global 을 저장하고 per_strategy 를 비운다. 실매매 원장만 대상이다(가상매매/측정만 전략은 제외).
# ---------------------------------------------------------------
RISK_LOSS_MAX_PCT = 20.0
RISK_COMBINED_MAX_PCT = 50.0
RISK_REENTRY_MAX_MIN = 390                 # 장 시간(09:00~15:30) 전체
RISK_CHECK_SEC = 3.0                       # 한도 점검 주기(초)
RISK_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_guard_state.json")
RISK_STREAK_MAX = 20                       # 연속 손실 청산 종료 횟수 상한
RISK_MINHOLD_MAX_MIN = 390                 # 진입 후 최소 보유 분 상한(장 시간 전체)
RISK_FIELDS = ("loss_pct", "reentry_min", "streak_n", "min_hold_min")


def _valid_risk_pct(v, hi):
    """0 이상 hi 이하의 유한한 숫자면 float(소수 둘째 자리), 아니면 None. 0 = 사용 안 함."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > hi:
            return None
    except (OverflowError, ValueError):
        return None
    return round(float(v), 2)


def _valid_risk_min(v):
    """0 이상 RISK_REENTRY_MAX_MIN 이하의 정수(분)면 int, 아니면 None. 0 = 사용 안 함."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > RISK_REENTRY_MAX_MIN or v != int(v):
            return None
    except (OverflowError, ValueError):
        return None
    return int(v)


def _valid_risk_int(v, hi):
    """0 이상 hi 이하의 정수면 int, 아니면 None. 0 = 사용 안 함."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v < 0 or v > hi or v != int(v):
            return None
    except (OverflowError, ValueError):
        return None
    return int(v)


def _default_risk_guard() -> dict:
    return {"global": {"loss_pct": 0.0, "reentry_min": 0, "combined_pct": 0.0, "streak_n": 0, "min_hold_min": 0}, "per_strategy": {}}


def _sanitize_risk_guard(raw) -> dict:
    """알 수 없는 전략키/범위 밖 값은 버리고 항상 유효한 {"global", "per_strategy"} 를 돌려준다."""
    out = _default_risk_guard()
    if not isinstance(raw, dict):
        return out
    g = raw.get("global")
    if isinstance(g, dict):
        v = _valid_risk_pct(g.get("loss_pct"), RISK_LOSS_MAX_PCT)
        if v is not None:
            out["global"]["loss_pct"] = v
        v = _valid_risk_min(g.get("reentry_min"))
        if v is not None:
            out["global"]["reentry_min"] = v
        v = _valid_risk_pct(g.get("combined_pct"), RISK_COMBINED_MAX_PCT)
        if v is not None:
            out["global"]["combined_pct"] = v
        v = _valid_risk_int(g.get("streak_n"), RISK_STREAK_MAX)
        if v is not None:
            out["global"]["streak_n"] = v
        v = _valid_risk_int(g.get("min_hold_min"), RISK_MINHOLD_MAX_MIN)
        if v is not None:
            out["global"]["min_hold_min"] = v
    per = raw.get("per_strategy")
    if isinstance(per, dict):
        for k in ALL_LEDGER_KEYS:                      # 표준 순서, 미지 키 제거
            p = per.get(k)
            if not isinstance(p, dict):
                continue
            one = {}
            v = _valid_risk_pct(p.get("loss_pct"), RISK_LOSS_MAX_PCT)
            if v is not None:
                one["loss_pct"] = v
            v = _valid_risk_min(p.get("reentry_min"))
            if v is not None:
                one["reentry_min"] = v
            v = _valid_risk_int(p.get("streak_n"), RISK_STREAK_MAX)
            if v is not None:
                one["streak_n"] = v
            v = _valid_risk_int(p.get("min_hold_min"), RISK_MINHOLD_MAX_MIN)
            if v is not None:
                one["min_hold_min"] = v
            if isinstance(p.get("combined"), bool):
                one["combined"] = p["combined"]
            if one:
                out["per_strategy"][k] = one
    return out


# ---------------------------------------------------------------
# ⭐ 2026-11-14 신규: C7(합의7) 재진입 선택 - 대시보드 "C7 재진입" 설정(c7_reentry). 키 c7 에만 적용한다.
#   loss_min        : 손실 청산 후 같은 방향 재진입 금지 분. -1 = 위험관리 설정을 따름(기본), 0 = 금지 없음, N = N분(위험관리의 전략별 reentry_min 을 C7 에 한해 덮어씀 - 위험관리와 같이 실매매 전용)
#   after_exit      : 합의 소멸 청산 뒤 같은 방향 재진입 방식. immediate = 즉시(기본, 새 합의 2분 확인) / reconfirm = 새 합의를 reconfirm_min 분 연속 확인 후 / block_day = 오늘 같은 방향 재진입 금지(반대 방향은 허용)
#   reconfirm_min   : after_exit=reconfirm 일 때 확인 분(2~30)
#   filter_on       : 청산 필터(분산7 규칙: 진입 후 지수 고점·저점 1.5% 이격 / 최근 20분 역방향 1.25%)를 C7 에 켠다. 필터 청산 후에는 filter_cool_min 분 같은 방향 재진입 대기
#   filter_cool_min : 필터 청산 후 같은 방향 재진입 대기 분(0~390)
#   가상매매·실매매 모두 filter_on/after_exit 를 적용하고, loss_min 은 위험관리와 같이 실매매에만 적용한다.
# ---------------------------------------------------------------
C7_RE_AFTER_EXIT = ("immediate", "reconfirm", "block_day")
C7_RE_DEFAULT = {"loss_min": -1, "after_exit": "immediate", "reconfirm_min": 5, "filter_on": False, "filter_cool_min": 10}

# ⭐ 2026-11-24 신규: 매수(진입) 횟수 제한 - 대시보드 "매수 횟수 제한" 설정(entry_limit). 모든 실매매·가상매매 전략에 각각 적용한다(2026-12-29 설정 통일).
#   ⭐ 2026-11-24(2): 전략별 개별 설정 추가 - take_profit/risk_guard 와 같은 "전체값 + 전략별 개별값" 구조.
#     전체값(최상위 enabled/max_entries/scope)은 개별값이 없는 모든 전략이 따르고,
#     per_strategy {전략키: {enabled?, max_entries?, scope?}} 는 필드별 개별값이다(없는 필드 = 전체값을 따름, enabled=False = 그 전략만 제한 없음).
#     대시보드 "전체 적용"은 전체값을 저장하고 per_strategy 를 비운다.
#   "매수 1회" = 보유가 없던 방향에서 새로 진입(체결)한 것(원장 _ledger_buy 의 flat → 보유). 이미 보유 중인 포지션의 수량 조절(추가 매수)은 횟수에 넣지도, 막지도 않는다. 매도/청산은 무관.
#   enabled     : 사용 여부(기본 True)
#   max_entries : 하루 최대 횟수 1~ENTRY_LIMIT_MAX (기본 2)
#   scope       : all      = 모든 방향 합산 N회 (KODEX200 + 인버스)
#                 same     = 같은 방향: KODEX200 N회, 인버스 N회처럼 방향별로 각각 센다
#                 opposite = 다른 방향: 직전 진입과 반대 방향으로 바꿔 진입하는 횟수(방향 전환)가 N회 (같은 방향 재진입은 제한 없음)
#   진입 기록은 위험관리 상태(risk_guard_state.json 의 entries)에 날짜별로 저장돼 재시작해도 이어지고, 매일 0으로 시작한다.
ENTRY_LIMIT_SCOPES = ("same", "opposite", "all")
ENTRY_LIMIT_MAX = 20
ENTRY_LIMIT_DEFAULT = {"enabled": True, "max_entries": 2, "scope": "all"}
ENTRY_LIMIT_FIELDS = ("enabled", "max_entries", "scope")


def _valid_entry_max(v):
    """1 이상 ENTRY_LIMIT_MAX 이하의 유한한 정수면 int, 아니면 None(불리언/문자열/NaN/Infinity/소수 거부)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or v != int(v) or not (1 <= int(v) <= ENTRY_LIMIT_MAX):
            return None
    except (OverflowError, ValueError):
        return None
    return int(v)


def _entry_limit_fields(src) -> dict:
    """dict 에서 유효한 필드(enabled/max_entries/scope)만 뽑는다. 없거나 잘못된 필드는 빠진다."""
    one = {}
    if not isinstance(src, dict):
        return one
    if isinstance(src.get("enabled"), bool):
        one["enabled"] = src["enabled"]
    v = _valid_entry_max(src.get("max_entries"))
    if v is not None:
        one["max_entries"] = v
    if src.get("scope") in ENTRY_LIMIT_SCOPES:
        one["scope"] = src["scope"]
    return one


def _sanitize_entry_limit(raw) -> dict:
    """알 수 없는/범위 밖 값은 버리고 항상 유효한 entry_limit dict 를 돌려준다(대시보드 서버의 같은 이름 함수와 규칙 동일).
    구조: {"enabled", "max_entries", "scope"(전체값), "per_strategy": {전략키: {enabled?, max_entries?, scope?}}}."""
    out = dict(ENTRY_LIMIT_DEFAULT)
    out["per_strategy"] = {}
    if not isinstance(raw, dict):
        return out
    out.update(_entry_limit_fields(raw))
    per = raw.get("per_strategy")
    if isinstance(per, dict):
        for k in ALL_LEDGER_KEYS:                      # 표준 순서, 미지 키 제거
            one = _entry_limit_fields(per.get(k))
            if one:
                out["per_strategy"][k] = one
    return out


def _entry_limit_eff(cfg: dict, key: str) -> dict:
    """전략의 유효 설정 {enabled, max_entries, scope}: 개별값(있는 필드) → 전체값 순. 순수 함수."""
    eff = {f: (cfg or {}).get(f, ENTRY_LIMIT_DEFAULT[f]) for f in ENTRY_LIMIT_FIELDS}
    eff.update(((cfg or {}).get("per_strategy") or {}).get(key) or {})
    return eff


# ⭐ 2026-11-16 신규: 전략 번호(우선순위) - 대시보드 전략 카드의 "번호"(priority). {전략키: 1~999}. 작을수록 매매 루프에서 먼저 처리한다.
PRIORITY_MAX = 999
# ⭐ 2026-11-19: 저장된 전략 번호가 없을 때 맨 앞(실주문 그룹 안)에서 먼저 처리할 전략 - 조합 순위 5종 1위 / 4종 1위.
FRONT_DEFAULT_PRIORITY = {"pcm": 1, "pcn": 2, "pc8": 3, "pce": 4, "pcs": 5, "pcw": 6, "pcf": 7, "cc1": 8, "sw1c": 9, "sw1x": 10, "top4": 11, "sw4c": 12, "sw4x": 13, "cc3": 14, "sw3c": 15, "sw3x": 16}      # 2026-11-21(2): v1.13.84 개선 후보 3종을 1~3번으로(저장된 번호가 없을 때 기본) - 앙상블+일치 1 / +상관 중지 2 / 8창 3 / 기존 앙상블 4·5·6 / 개인반대(단일) 7 / 4종1위 8


def _sanitize_priority(raw) -> dict:
    """알 수 없는 키/범위 밖/정수 아닌 값은 버리고 항상 유효한 priority dict 를 돌려준다(대시보드 서버의 같은 이름 함수와 규칙 동일)."""
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k not in STRATEGY_MODE_VALID or isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            if v != v or v in (float("inf"), float("-inf")) or v != int(v) or not (1 <= int(v) <= PRIORITY_MAX):
                continue
            out[k] = int(v)
    return out


def _sanitize_c7_reentry(raw) -> dict:
    """알 수 없는/범위 밖 값은 버리고 항상 유효한 c7_reentry dict 를 돌려준다."""
    out = dict(C7_RE_DEFAULT)
    if not isinstance(raw, dict):
        return out

    def _iv(v, lo, hi):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        try:
            if not math.isfinite(v) or v != int(v):
                return None
        except (OverflowError, ValueError):
            return None
        return int(v) if lo <= int(v) <= hi else None
    v = _iv(raw.get("loss_min"), -1, RISK_REENTRY_MAX_MIN)
    if v is not None:
        out["loss_min"] = v
    if raw.get("after_exit") in C7_RE_AFTER_EXIT:
        out["after_exit"] = raw["after_exit"]
    v = _iv(raw.get("reconfirm_min"), 2, 30)
    if v is not None:
        out["reconfirm_min"] = v
    if isinstance(raw.get("filter_on"), bool):
        out["filter_on"] = raw["filter_on"]
    v = _iv(raw.get("filter_cool_min"), 0, RISK_REENTRY_MAX_MIN)
    if v is not None:
        out["filter_cool_min"] = v
    return out


def _c7_re_cfg(cfg: Optional[dict] = None) -> dict:
    """C7 재진입 설정(검증된 값). cfg 가 없으면 설정 캐시만 읽는다(원장 처리 중 네트워크 지연 방지)."""
    try:
        if cfg is None:
            cfg = _strategy_settings_cache.get("value") or {}
        return _sanitize_c7_reentry(cfg.get("c7_reentry"))
    except Exception:
        return dict(C7_RE_DEFAULT)


def _default_strategy_settings() -> dict:
    _d = {"mode": STRATEGY_MODE_DEFAULT,
            # ⭐ 2026-10-11 신규: 매매 방식 복수 선택. 선택된 방식은 각자 전용 원장으로 병행 매매한다.
            # "mode"는 구버전 호환용(modes의 첫 항목)이고, 매매 판단은 항상 "modes"로 한다.
            "modes": [STRATEGY_MODE_DEFAULT],
            "a10b_interval_min": A10B_INTERVAL_MIN,
            "enabled": ["personal"],
            "directions": {k: TRADE_DIRECTION_DEFAULT for k in STRATEGY_KEYS},
            "consensus_direction": TRADE_DIRECTION_DEFAULT,
            "pair_keys": list(PAIR_KEYS_DEFAULT),
            "pair_direction": TRADE_DIRECTION_DEFAULT,
            # ⭐ 2026-09-23 신규: "유사도 최고(자동)" 모드 전용 방향 설정. consensus_direction/
            # pair_direction과 같은 의미(follow=그 주체 증가→KODEX200/감소→인버스, reverse=반대).
            "similarity_direction": TRADE_DIRECTION_DEFAULT,
            # ⭐ 2026-09-24 신규: 다수결/2개 조합/유사도 최고 공통 수량가중 옵션(off/agree_count).
            "qty_weight": QTY_WEIGHT_DEFAULT,
            # ⭐ 2026-09-26 신규: 리더선정(유사도 최고 주체 선정) 최소 임계값(0.0~1.0).
            "similarity_leader_threshold": SIMILARITY_LEADER_THRESHOLD_DEFAULT,
            # ⭐ 2026-09-26 신규: "전략5(지수반등)" - 다른 매매 방식과 무관하게 독립적으로
            # 켜고 끄는 스위치 + 진입/청산 임계값(%, 소수점 가능). 기본은 꺼짐(off)이며,
            # 켠 상태에선 대시보드에서 골라둔 매매 방식(1~4)과 항상 병행 실행된다.
            "idx_momentum_enabled": False,
            "idx_momentum_entry_pct": IDX_MOMENTUM_ENTRY_PCT_DEFAULT,
            "idx_momentum_exit_pct": IDX_MOMENTUM_EXIT_PCT_DEFAULT,
            # ⭐ 2026-10-11 신규: B8b 사용 여부 - mode == "b8b"에서 파생(아래 _sanitize_strategy_settings)
            "b8b_enabled": False,
            # ⭐ 2026-10-11 신규: A10b 사용 여부 - mode == "a10b"에서 파생
            "a10b_enabled": False,
            # ⭐ 2026-10-18 신규: S4 사용 여부 - mode == "s4"에서 파생
            "s4_enabled": False,
            # ⭐ 2026-10-21 신규: A8 사용 여부 - mode == "a8"에서 파생
            "a8_enabled": False,
            # ⭐ 2026-10-21 신규: A7a 사용 여부 - mode == "a7a"에서 파생
            "a7a_enabled": False,
            # ⭐ 2026-12-09 신규: 조합4개 사용 여부 - mode == "s15"에서 파생(4개 레그 일괄)
            "s15_enabled": False,
            # ⭐ 2026-12-12 신규: A 모멘텀 전환 사용 여부(mode == "amom" 에서 파생) + 파라미터(기본 A2) / 조합4개 선택 옵션 ①+②(기본 꺼짐)
            "amom_enabled": False,
            "amom_params": dict(AMOM_PARAMS_DEFAULT),
            "amom_chase": True,      # 2026-12-29: 추격금지(세 구간 모두 흑자·개선된 경우만 기본 적용)
            "s15_opts": dict(S15_OPTS_DEFAULT),
            # ⭐ 2026-10-24 신규: V(H9청산/H11컷) 사용 여부 - mode == "vh9"/"vh11"에서 파생
            "vh9_enabled": False,
            "vh11_enabled": False,
            # ⭐ 2026-10-18 신규: S5U 사용 여부(mode == "s5u"에서 파생) + 진입/청산/손절 %
            "s5u_enabled": False,
            "s5u_entry_pct": S5U_ENTRY_PCT_DEFAULT, "s5u_exit_pct": S5U_EXIT_PCT_DEFAULT, "s5u_stop_pct": S5U_STOP_PCT_DEFAULT,
            # ⭐ 2026-10-16 신규: 방식별 매매간격(분). 0 = 공통 매매간격 사용.
            "interval_min_individual": 0, "interval_min_consensus": 0,
            "interval_min_pair": 0, "interval_min_similarity": 0,
            "interval_min_idx_momentum": 0, "interval_min_s5u": 0,
            # ⭐ 2026-10-16 신규: B8b / A10b 파라미터(대시보드에서 변경)
            "b8b_interval_min": B8B_INTERVAL_MIN, "b8b_edge": B8B_EDGE, "b8b_min_votes": B8B_MIN_VOTES,
            "a10b_tol": A10B_TOL, "a10b_min_votes": A10B_MIN_VOTES,
            # ⭐ 일일 손실한도(원, 수기 입력). 0=미사용.
            "loss_limit_total_krw": LOSS_LIMIT_DEFAULTS_KRW["total"],
            "loss_limit_strategy_krw": LOSS_LIMIT_DEFAULTS_KRW["strategy"],
            "loss_limit_b8b_krw": LOSS_LIMIT_DEFAULTS_KRW["b8b"],
            "loss_limit_a10b_krw": LOSS_LIMIT_DEFAULTS_KRW["a10b"],
            "loss_limit_s4_krw": LOSS_LIMIT_DEFAULTS_KRW["s4"],
            "loss_limit_s5u_krw": LOSS_LIMIT_DEFAULTS_KRW["s5u"],
            "loss_limit_a8_krw": LOSS_LIMIT_DEFAULTS_KRW["a8"],
            "loss_limit_a7a_krw": LOSS_LIMIT_DEFAULTS_KRW["a7a"],
            "loss_limit_vh9_krw": LOSS_LIMIT_DEFAULTS_KRW["vh9"],
            "loss_limit_vh11_krw": LOSS_LIMIT_DEFAULTS_KRW["vh11"],
            # ⭐ 2026-10-25 신규: 코드 고정값 설정화(전 전략 공통). {키: 값} - 키/범위는 TUNING 레지스트리(_tuning_registry) 참조.
            "tuning": {},
            # ⭐ 2026-11-05 신규: 익절 설정(전체 % + 전략별 개별 %). 0 = 미사용.
            "take_profit": _default_take_profit(),
            # ⭐ 2026-11-11 신규: 위험관리(전략별/전체 한도%·재진입금지 분·합산한도%).
            "risk_guard": _default_risk_guard(),
            # ⭐ 2026-11-14 신규: C7 재진입 선택(손실 청산 후 재진입 금지 분 / 합의 소멸 청산 후 재진입 방식 / 필터 청산 + 대기)
            "c7_reentry": dict(C7_RE_DEFAULT),
            # ⭐ 2026-11-24 신규: 매수(진입) 횟수 제한(전략별 하루 N회 / 방향 기준 all·same·opposite)
            "entry_limit": _sanitize_entry_limit(None),
            "verify_opts": _sanitize_verify_opts(None),      # ⭐ 2026-12-05: 검증 옵션(규칙 A / 추가전략, 기본 꺼짐)
            "rest_rule": _sanitize_rest_rule(None),          # ⭐ 2026-12-06: 전일 급등 다음날 쉬기 / 거울매매(기본 꺼짐)
            "late_cut": _sanitize_late_cut(None),            # ⭐ 2026-12-07: 늦은 시각(기본 13:30) 이후 신규 진입 무시(기본 꺼짐)
            "priority": {}}      # ⭐ 2026-11-16: 전략 번호(우선순위)
    # ⭐ 2026-10-24: V_VARIANTS 전략(vh9/vh11 + 신규 7종)의 사용 여부(mode 에서 파생)/손실한도 기본값
    for _k in V_VARIANTS:
        _d[f"{_k}_enabled"] = False
        _d[f"loss_limit_{_k}_krw"] = LOSS_LIMIT_DEFAULTS_KRW[_k]
    return _d


def _sanitize_amom_params(raw) -> dict:
    """⭐ 2026-12-12: A 전략 파라미터(t0 HH:MM / interval 분 / k % / idx_filter). 잘못된 값은 A2 기본값."""
    if AM_AVAILABLE:
        try:
            return AM.sanitize_params(raw)
        except Exception:
            pass
    return dict(AMOM_PARAMS_DEFAULT)


def _sanitize_s15_opts(raw) -> dict:
    """⭐ 2026-12-12: 조합4개 선택 옵션 ①+②. 알 수 없는 값/범위 밖 값은 기본값(꺼짐/100bp/50%)."""
    out = dict(S15_OPTS_DEFAULT)
    if not isinstance(raw, dict):
        return out
    for k in ("chase", "a_blend"):
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    bp = raw.get("chase_bp")
    if isinstance(bp, (int, float)) and not isinstance(bp, bool) and math.isfinite(bp) and S15_OPTS_BP_RANGE[0] <= bp <= S15_OPTS_BP_RANGE[1]:
        out["chase_bp"] = float(bp) if bp != int(bp) else int(bp)
    w = raw.get("a_blend_w")
    if isinstance(w, (int, float)) and not isinstance(w, bool) and math.isfinite(w) and S15_OPTS_W_RANGE[0] <= w <= S15_OPTS_W_RANGE[1]:
        out["a_blend_w"] = float(w)
    return out


def _sanitize_strategy_settings(raw) -> dict:
    """알 수 없는 값은 버리고 기본값으로 채운다(항상 유효한 dict를 돌려준다)."""
    out = _default_strategy_settings()
    if not isinstance(raw, dict):
        return out
    if raw.get("mode") in STRATEGY_MODE_VALID:
        out["mode"] = raw["mode"]
    # ⭐ 2026-10-11: modes(목록)가 있으면 그대로(표준 순서, 중복/미지값 제거 - 빈 목록=측정만), 없으면
    # 구버전 단일 mode를 [mode]로 승격한다.
    if isinstance(raw.get("modes"), list):
        out["modes"] = [m for m in STRATEGY_MODE_VALID if m in raw["modes"]]
    elif raw.get("mode") in STRATEGY_MODE_VALID:
        out["modes"] = [raw["mode"]]
    _ai = raw.get("a10b_interval_min")
    if isinstance(_ai, (int, float)) and not isinstance(_ai, bool) and math.isfinite(_ai) and int(_ai) == _ai and int(_ai) in A10B_INTERVAL_VALID:
        out["a10b_interval_min"] = int(_ai)
    enabled = raw.get("enabled")
    if isinstance(enabled, list):
        out["enabled"] = [k for k in STRATEGY_KEYS if k in enabled]   # 표준 순서, 중복/미지값 제거
    # ⭐ 2026-09-23 신규: pair_keys는 반드시 STRATEGY_KEYS 중 "서로 다른 2개 이상"이어야
    # 한다 - 그 외(1개/3개/중복/미지값 포함)는 통째로 무시하고 기본 조합을 유지한다.
    pair_keys = raw.get("pair_keys")
    if isinstance(pair_keys, list):
        picked = [k for k in PAIR_CHOICE_KEYS if k in pair_keys]   # 표준 순서, 중복/미지값 제거
        if len(picked) >= 2:   # 2026-10-14: 2개 이상 선택 허용
            out["pair_keys"] = picked
    if raw.get("pair_direction") in (TRADE_DIRECTION_FOLLOW, TRADE_DIRECTION_REVERSE):
        out["pair_direction"] = raw["pair_direction"]
    if raw.get("similarity_direction") in (TRADE_DIRECTION_FOLLOW, TRADE_DIRECTION_REVERSE):
        out["similarity_direction"] = raw["similarity_direction"]
    if raw.get("qty_weight") in QTY_WEIGHT_VALID:
        out["qty_weight"] = raw["qty_weight"]
    slt = raw.get("similarity_leader_threshold")
    if isinstance(slt, (int, float)) and not isinstance(slt, bool) and 0.0 <= slt <= 1.0:
        out["similarity_leader_threshold"] = float(slt)
    if isinstance(raw.get("idx_momentum_enabled"), bool):
        out["idx_momentum_enabled"] = raw["idx_momentum_enabled"]

    ep = raw.get("idx_momentum_entry_pct")
    if isinstance(ep, (int, float)) and not isinstance(ep, bool) and 0.0 < ep <= 5.0:
        out["idx_momentum_entry_pct"] = float(ep)
    xp = raw.get("idx_momentum_exit_pct")
    if isinstance(xp, (int, float)) and not isinstance(xp, bool) and 0.0 < xp <= 5.0:
        out["idx_momentum_exit_pct"] = float(xp)
    def _num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    for _k, _d in (("s5u_entry_pct", S5U_ENTRY_PCT_DEFAULT), ("s5u_exit_pct", S5U_EXIT_PCT_DEFAULT), ("s5u_stop_pct", S5U_STOP_PCT_DEFAULT)):
        _v = raw.get(_k)
        if _num(_v) and S5U_PCT_RANGE[0] <= _v <= S5U_PCT_RANGE[1]:
            out[_k] = float(_v)
    for _k in list(MODE_INTERVAL_KEYS.values()) + list(PRICE_MODE_INTERVAL_KEYS.values()):
        _v = raw.get(_k)
        if _num(_v) and int(_v) == _v and (_v == 0 or MODE_INTERVAL_MIN_RANGE[0] <= _v <= MODE_INTERVAL_MIN_RANGE[1]):
            out[_k] = int(_v)
    _v = raw.get("b8b_interval_min")
    if _num(_v) and int(_v) == _v and B8B_INTERVAL_MIN_RANGE[0] <= _v <= B8B_INTERVAL_MIN_RANGE[1]:
        out["b8b_interval_min"] = int(_v)
    _v = raw.get("b8b_edge")
    if _num(_v) and B8B_EDGE_RANGE[0] <= _v <= B8B_EDGE_RANGE[1]:
        out["b8b_edge"] = float(_v)
    _v = raw.get("a10b_tol")
    if _num(_v) and A10B_TOL_RANGE[0] <= _v <= A10B_TOL_RANGE[1]:
        out["a10b_tol"] = float(_v)
    for _k in ("b8b_min_votes", "a10b_min_votes"):
        _v = raw.get(_k)
        if _num(_v) and int(_v) == _v and int(_v) in VOTES_VALID:
            out[_k] = int(_v)
    for _kind in LOSS_LIMIT_DEFAULTS_KRW:
        _lv = _valid_loss_limit(raw.get(f"loss_limit_{_kind}_krw"))
        if _lv is not None:
            out[f"loss_limit_{_kind}_krw"] = _lv
    dirs = raw.get("directions")
    if isinstance(dirs, dict):
        for k in STRATEGY_KEYS:
            if dirs.get(k) in (TRADE_DIRECTION_FOLLOW, TRADE_DIRECTION_REVERSE):
                out["directions"][k] = dirs[k]
    if raw.get("consensus_direction") in (TRADE_DIRECTION_FOLLOW, TRADE_DIRECTION_REVERSE):
        out["consensus_direction"] = raw["consensus_direction"]
    # ⭐ 2026-10-11: 지수반등/B8b는 별도 스위치가 아니라 mode에서 파생한다(서버와 동일 규칙, 병행 방지).
    out["mode"] = out["modes"][0] if out["modes"] else STRATEGY_MODE_DEFAULT      # 구버전 호환(대표 방식)
    out["idx_momentum_enabled"] = (STRATEGY_MODE_IDX_MOMENTUM in out["modes"])
    out["b8b_enabled"] = (STRATEGY_MODE_B8B in out["modes"])
    out["a10b_enabled"] = (STRATEGY_MODE_A10B in out["modes"])
    out["s4_enabled"] = (STRATEGY_MODE_S4 in out["modes"])
    out["s5u_enabled"] = (STRATEGY_MODE_S5U in out["modes"])
    out["a8_enabled"] = (STRATEGY_MODE_A8 in out["modes"])
    out["a7a_enabled"] = (STRATEGY_MODE_A7A in out["modes"])
    out["s15_enabled"] = (STRATEGY_MODE_S15 in out["modes"])
    out["amom_enabled"] = (STRATEGY_MODE_AMOM in out["modes"])
    if isinstance(raw.get("amom_chase"), bool):
        out["amom_chase"] = raw["amom_chase"]
    out["amom_params"] = _sanitize_amom_params(raw.get("amom_params"))      # ⭐ 2026-12-12
    out["s15_opts"] = _sanitize_s15_opts(raw.get("s15_opts"))               # ⭐ 2026-12-12
    for _k in V_VARIANTS:                      # vh9/vh11 + 2026-10-24 신규 7종(mode == 키)
        out[f"{_k}_enabled"] = (_k in out["modes"])
    # ⭐ 2026-10-18: 대시보드가 보내는 전략별 설정({전략: {start_time, params, use_optimal}}) - 검증은 strategy_params 가 한다
    if isinstance(raw.get("strategy_params"), dict):
        out["strategy_params"] = raw["strategy_params"]
    out["take_profit"] = _sanitize_take_profit(raw.get("take_profit"))      # ⭐ 2026-11-05: 익절 설정
    out["risk_guard"] = _sanitize_risk_guard(raw.get("risk_guard"))      # ⭐ 2026-11-11: 위험관리 설정
    out["c7_reentry"] = _sanitize_c7_reentry(raw.get("c7_reentry"))      # ⭐ 2026-11-14: C7 재진입 선택
    out["entry_limit"] = _sanitize_entry_limit(raw.get("entry_limit"))      # ⭐ 2026-11-24: 매수(진입) 횟수 제한
    out["verify_opts"] = _sanitize_verify_opts(raw.get("verify_opts"))      # ⭐ 2026-12-05: 검증 옵션(규칙 A / 추가전략)
    out["rest_rule"] = _sanitize_rest_rule(raw.get("rest_rule"))      # ⭐ 2026-12-06: 전일 급등 다음날 쉬기 / 거울매매
    out["late_cut"] = _sanitize_late_cut(raw.get("late_cut"))      # ⭐ 2026-12-07: 늦은 시각 이후 신규 진입 무시
    out["priority"] = _sanitize_priority(raw.get("priority"))      # ⭐ 2026-11-16: 전략 번호(우선순위)
    out["tuning"] = _sanitize_tuning(raw.get("tuning"))      # ⭐ 2026-10-25: 코드 고정값 설정화(범위 밖/미지 키는 버림)
    return out


# ---------------------------------------------------------------
# ⭐ 2026-10-12 신규: 측정만(매매 미적용) 전략의 가상매매.
# 매매 적용이 꺼진 전략도 같은 신호/같은 수량으로 가상 체결(현재가, 수수료 반영)해 별도 원장
# (strategy_ledger_virtual.json)에 기록한다. 실주문/계좌/실원장/원장대조/손실한도/알림과 완전히 분리되며,
# 대시보드 종합/당일누적수익금에는 합산하지 않는다(매매 적용 전략만 합산).
# ---------------------------------------------------------------
_virt_local = threading.local()


def _virt_on() -> bool:
    return bool(getattr(_virt_local, "on", False))


class _virtual_ctx:
    def __init__(self, on: bool):
        self.on = bool(on)
        self.prev = False

    def __enter__(self):
        self.prev = _virt_on()
        _virt_local.on = self.on
        return self

    def __exit__(self, *a):
        _virt_local.on = self.prev
        return False


_loss_ctx = {"day": None, "limits": None}


def _loss_limit(kind: str) -> int:
    if _virt_on() and kind == "total":
        return 0          # 전체 합산 한도는 실매매 합계 전용(가상 전략을 모두 더하면 의미가 없다). 나머지 한도는 실매매와 같다
    return _loss_limit_real(kind)


def _loss_limit_real(kind: str) -> int:
    """대시보드에서 수기 입력한 일일 손실한도(원). 조회 실패/미설정이면 기본값. 한도를 바꾸거나 날짜가 바뀌면
    이전의 '한도 도달' 경고와 당일 1회 알림 기록을 초기화한다(한도를 올려도 경고가 남아 있거나, 다시 도달해도
    알림이 안 가는 일 방지)."""
    try:
        cfg = get_strategy_settings()
    except Exception:
        cfg = _default_strategy_settings()
    limits = tuple(_valid_loss_limit(cfg.get(f"loss_limit_{k}_krw")) if _valid_loss_limit(cfg.get(f"loss_limit_{k}_krw")) is not None
                   else LOSS_LIMIT_DEFAULTS_KRW[k] for k in LOSS_LIMIT_KINDS)
    day = datetime.now(KST).date().isoformat()
    if _loss_ctx["day"] != day or _loss_ctx["limits"] != limits:
        if _loss_ctx["limits"] is not None and _loss_ctx["limits"] != limits:
            logger.info("[손실한도] 변경: " + ", ".join(
                f"{k} {a:,}→{b:,}원" for k, a, b in zip(LOSS_LIMIT_KINDS, _loss_ctx["limits"], limits) if a != b) + " (0=미사용)")
        for _code in [c for c in _warnings if c.startswith("loss:")]:
            _warnings.pop(_code, None)
        _loss_alerted.clear()
        _loss_ctx["day"], _loss_ctx["limits"] = day, limits
    return limits[LOSS_LIMIT_KINDS.index(kind)]


def _loss_limit_strategy() -> int:
    return _loss_limit("strategy")


def _total_loss_hit() -> bool:
    """전체 일일 손실한도: 모든 실매매 전략의 당일 손익(실현+평가) 합계가 -한도 이하면 True(전 전략 신규 진입 중지, 청산은 허용).
    한도 0=미사용, 가상매매는 대상 아님. 계산 실패 시 False(전체 한도 때문에 정상 매매를 막지 않는다)."""
    try:
        lim = _loss_limit("total")
        if lim <= 0:
            return False
        ledger = _load_strategy_ledger()
        total = sum(_strategy_pnl(ledger, k) for k in ALL_LEDGER_KEYS if k in ledger.get("strategies", {}))
        if total > -lim:
            return False
        today_str = datetime.now(KST).date().isoformat()
        msg = f"전체 당일 손실 한도 도달(합계 {total:,.0f}원 ≤ -{lim:,}원) - 전 전략 신규 진입 중지(청산만 허용)"
        _set_warning("loss:total", msg)
        if (today_str, "__total__") not in _loss_alerted:        # 로그·알림은 하루 1회(전략마다 매 평가 호출되므로)
            _loss_alerted.add((today_str, "__total__"))
            logger.warning(f"[전체손실한도] {msg}")
            notify_alert("warning", msg)
        return True
    except Exception as e:
        logger.debug(f"[전체손실한도] 계산 실패(무시): {e}")
        return False


def _loss_limit_b8b() -> int:
    return _loss_limit("b8b")


def _loss_limit_a10b() -> int:
    return _loss_limit("a10b")


def _loss_limit_s4() -> int:
    return _loss_limit("s4")


def _loss_limit_s5u() -> int:
    return _loss_limit("s5u")


def _loss_limit_a8() -> int:
    return _loss_limit("a8")


def _loss_limit_a7a() -> int:
    return _loss_limit("a7a")


def _loss_limit_vh9() -> int:
    return _loss_limit("vh9")


def _loss_limit_vh11() -> int:
    return _loss_limit("vh11")


def _get_strategy_settings_raw(force: bool = False) -> dict:
    now = time.time()
    if not force and _strategy_settings_cache["value"] is not None \
            and (now - _strategy_settings_cache["ts"]) < STRATEGY_SETTINGS_CACHE_TTL_SEC:
        return _strategy_settings_cache["value"]

    if not force and _dashboard_recently_failed("strategy_settings"):
        if _strategy_settings_cache["value"] is not None:
            return _strategy_settings_cache["value"]
        try:
            if os.path.exists(STRATEGY_SETTINGS_LOCAL_CACHE_FILE):
                with open(STRATEGY_SETTINGS_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                    return _sanitize_strategy_settings(json.load(f))
        except Exception as _e:
            logging.getLogger("main").debug(f"[무시된 예외] {_e!r}")
        return _default_strategy_settings()

    try:
        resp = requests.get(DASHBOARD_STRATEGY_SETTINGS_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        cfg = _sanitize_strategy_settings(resp.json())
        old = _strategy_settings_cache["value"]
        if old is not None and old != cfg:
            logger.info(f"[전략설정] 변경 감지: 매매방식 {old.get('modes')} → {cfg.get('modes')}, 매매적용 {old['enabled']} → {cfg['enabled']}, 방향 {old['directions']} → {cfg['directions']}, 수량가중 {old.get('qty_weight')} → {cfg.get('qty_weight')}, 손실한도(일반/B8b/A10b) {old.get('loss_limit_strategy_krw')}/{old.get('loss_limit_b8b_krw')}/{old.get('loss_limit_a10b_krw')} → {cfg.get('loss_limit_strategy_krw')}/{cfg.get('loss_limit_b8b_krw')}/{cfg.get('loss_limit_a10b_krw')}")
        _strategy_settings_cache["value"] = cfg
        _strategy_settings_cache["ts"] = now
        try:
            _atomic_write_json(STRATEGY_SETTINGS_LOCAL_CACHE_FILE, cfg, ensure_ascii=False)
        except Exception as e:
            logger.debug(f"전략설정 로컬 캐시 저장 실패 (무시): {e}")
        return cfg
    except Exception as e:
        _mark_dashboard_failed("strategy_settings")
        if _strategy_settings_cache["value"] is not None:
            logger.warning(f"전략설정 조회 실패 - 캐시된 값 재사용: {e}")
            return _strategy_settings_cache["value"]
        try:
            if os.path.exists(STRATEGY_SETTINGS_LOCAL_CACHE_FILE):
                with open(STRATEGY_SETTINGS_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                    cfg = _sanitize_strategy_settings(json.load(f))
                logger.warning(f"전략설정 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시 사용: {e}")
                _strategy_settings_cache["value"] = cfg
                _strategy_settings_cache["ts"] = now
                return cfg
        except Exception as _e:
            logging.getLogger("main").debug(f"[무시된 예외] {_e!r}")
        logger.warning(f"전략설정 조회 실패, 캐시도 없음 - 기본값(개인만 매매, follow) 사용: {e}")
        return _default_strategy_settings()


PARAM_FREEZE_FROM_HHMM = "08:50"         # ⭐ v5.27: 이 시각 전에는 고정하지 않고 live 값을 쓴다(자정 직후 첫 조회에 고정돼 당일 아침 변경이 무시되던 문제)
FREEZE_STRATEGY_PARAMS_INTRADAY = True   # ⭐ v5.26: 전략별 파라미터/시작시각을 하루 단위로 고정(장중 변경은 다음 거래일부터)
STRATEGY_PARAMS_FROZEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "strategy_params_frozen.json")
_param_freeze = {"day": None, "vals": {}, "loaded": False}


def _freeze_keys() -> list:
    keys = ["strategy_start"]
    try:
        for m in _sp.CFG_KEYS.values():
            keys.extend(m.values())
    except Exception as _e:
        logging.getLogger("main").debug(f"[무시된 예외] {_e!r}")
    return keys


def _apply_param_freeze_impl(cfg: dict) -> dict:
    """⭐ v5.26: 오늘 첫 조회 시점의 전략별 설정값을 그날 내내 쓴다. 장중에 최적값 스위치/수동값/대시보드 값이 바뀌면
    B8b/A10b/S4 슬롯 격자와 간격이 바뀌어 같은 날 추가 매매가 나갈 수 있어서다. 파일에 저장해 재시작해도 유지한다."""
    try:
        today = datetime.now(KST).date().isoformat()
        fz = _param_freeze
        if not fz["loaded"]:
            fz["loaded"] = True
            try:
                if os.path.exists(STRATEGY_PARAMS_FROZEN_FILE):
                    with open(STRATEGY_PARAMS_FROZEN_FILE, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    if isinstance(raw, dict) and isinstance(raw.get("vals"), dict):
                        fz["day"], fz["vals"] = raw.get("day"), raw["vals"]
            except Exception as e:
                logger.warning(f"[전략설정] 고정값 파일 읽기 실패(오늘 값으로 새로 고정): {e}")
        if fz["day"] != today:
            if datetime.now(KST).strftime("%H:%M") < PARAM_FREEZE_FROM_HHMM:
                return cfg      # ⭐ v5.27: 장 시작 전(08:50 이전)엔 고정하지 않는다 - 전날 고정값도 쓰지 않고 live 값 사용
            if _dashboard_recently_failed("strategy_settings"):
                return cfg      # 대시보드 조회 실패 직후의 기본값/캐시로 하루를 고정하지 않는다(조회가 되면 그때 고정)
            fz["vals"] = {k: cfg[k] for k in _freeze_keys() if k in cfg}
            fz["day"] = today
            try:
                _atomic_write_json(STRATEGY_PARAMS_FROZEN_FILE, {"day": today, "vals": fz["vals"]}, ensure_ascii=False)
            except Exception as e:
                logger.warning(f"[전략설정] 고정값 저장 실패(메모리 고정은 유지): {e}")
            logger.info(f"[전략설정] {today} 전략별 설정 고정: {sorted(k for k in fz['vals'] if k != 'strategy_start')}")
        out = dict(cfg)
        out.update(fz["vals"])
        return out
    except Exception as e:
        logger.warning(f"[전략설정] 하루 고정 적용 실패(고정 없이 사용): {e}")
        return cfg


_param_freeze_lock = threading.RLock()


def _apply_param_freeze(cfg: dict) -> dict:
    """⭐ v5.30: 매매/하우스키핑 스레드가 하루 첫 고정 시점에 동시에 들어와도 한 번만 고정되도록 잠근다."""
    with _param_freeze_lock:
        return _apply_param_freeze_impl(cfg)


# ---------------------------------------------------------------
# ⭐ 2026-10-25 신규: 코드에 고정돼 있던 전략 설정값을 설정으로 열었다(전 전략 공통 방식).
#   값을 정하는 곳(우선순위): ① 대시보드 설정의 "tuning" 항목({키: 값}) ② strategy_tuning.json(같은 폴더, 첫 실행 때 기본값 견본이 생김) ③ 코드 기본값.
#   - 키·범위는 아래 _tuning_registry() 에 있다. 범위 밖/형식 오류 값은 그 항목만 무시하고 기본값을 쓴다(1회 경고).
#   - 반영 방식: 해당 모듈 상수(예: A8_GAP_HOLD_SEC)를 바꿔 끼운다. 그래서 전략 코드는 그대로이고 상수를 읽는 모든 곳에 같이 적용된다.
#   - 하루 고정: 전략별 파라미터와 같은 규칙(v5.26)으로 08:50 이후 첫 조회 값을 그날 내내 쓰고(strategy_tuning_frozen.json), 바뀐 값은 다음 거래일부터 반영.
#     FREEZE_TUNING_INTRADAY=False 면 바로 반영.
#   - 일부러 열지 않은 것: 15:20/15:25 마감 시각·거래정지 판정·수수료·계좌/원장 안전장치(장중에 바뀌면 위험).
# ---------------------------------------------------------------
TUNING_FILE = os.path.join(SCRIPT_DIR, "strategy_tuning.json")
TUNING_FROZEN_FILE = os.path.join(SCRIPT_DIR, "strategy_tuning_frozen.json")
FREEZE_TUNING_INTRADAY = True
TUNING_FILE_CHECK_SEC = 5.0
# ⭐ 2026-10-25: 수량 배수(X 증폭의 0.5배 등) 적용 방식. floor1=내림(최소 1주, 종전) / round1=반올림(최소 1주) /
#   skip=줄여야 하는데 1주 미만이 되면(고정수량 1주 등) 그 진입을 건너뜀 - 백테스트의 0.5배 금액보다 크게 들어가는 것을 막는다.
XF_CUT_QTY_MODE = "floor1"
XF_CUT_QTY_MODES = ("floor1", "round1", "skip")

_tuning_lock = threading.RLock()
_TUNING_REG = None
_tuning_cur: dict = {}
_tuning_sig = None
_tuning_fz = {"day": None, "vals": {}, "loaded": False}
_tuning_file_cache = {"stamp": None, "vals": {}, "checked": 0.0}
_tuning_warned = set()
_HMS_RE = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\s*$")


def _tuning_registry() -> dict:
    """{키: 항목}. 항목 = kind(int/float/bool/hms/enum), lo/hi/choices(검증), default, get/set, label, group. 처음 부를 때 한 번 만들며 default 는 그때의 코드 값이다."""
    global _TUNING_REG
    if _TUNING_REG is not None:
        return _TUNING_REG
    with _tuning_lock:
        if _TUNING_REG is not None:
            return _TUNING_REG
        reg = {}

        def add(key, kind, getter, setter, lo=None, hi=None, choices=None, label="", group=""):
            reg[key] = {"kind": kind, "lo": lo, "hi": hi, "choices": choices, "label": label, "group": group,
                        "get": getter, "set": setter, "default": getter()}

        def gl(name, kind, lo=None, hi=None, choices=None, label="", group=""):      # 모듈 상수
            add(name, kind, (lambda n=name: globals()[n]), (lambda v, n=name: globals().__setitem__(n, v)), lo, hi, choices, label, group)

        def dc(key, dct_name, field, kind, lo=None, hi=None, label="", group=""):      # 모듈 dict 의 항목
            add(key, kind, (lambda d=dct_name, f=field: globals()[d][f]), (lambda v, d=dct_name, f=field: globals()[d].__setitem__(f, v)), lo, hi, None, label, group)

        T0, T1 = "09:00:00", "15:30:00"
        # X 확인 필터(xs4a/xa11/xvb/xvc/xs4b/xs4c/xs4d/xs4e/xvd 공통)
        dc("XF_Z", "XF_PARAMS", "z", "float", 0.0, 5.0, "X: 프로그램·미결제약정 변화 z 기준", "X")
        dc("XF_BOOST", "XF_PARAMS", "boost", "float", 1.0, 5.0, "X: 우호 구간 수량 배수", "X")
        dc("XF_CUT", "XF_PARAMS", "cut", "float", 0.1, 1.0, "X: 비우호 구간 수량 배수", "X")
        dc("XF_SPREAD", "XF_PARAMS", "spread", "float", 1.0, 20.0, "X: 호가폭 비우호 기준(틱 이상)", "X")
        dc("XF_SPREAD_GOOD", "XF_PARAMS", "spread_good", "float", 0.0, 10.0, "X: 호가폭 우호 기준(틱 이하)", "X")
        dc("XF_RNG", "XF_PARAMS", "rng", "float", 0.5, 0.99, "X: 고저위치 비우호 기준(우호는 1-이 값)", "X")
        gl("XF_MAX_AGE_SEC", "float", 60.0, 1800.0, label="X: 마지막 유효값 허용 나이(초)", group="X")
        gl("XF_Z_WINDOW", "int", 15, 240, label="X: z 관찰 길이(분)", group="X")
        gl("XF_Z_MIN_N", "int", 5, 120, label="X: z 최소 표본 수", group="X")
        gl("XF_CUT_QTY_MODE", "enum", choices=XF_CUT_QTY_MODES, label="수량 배수 처리(floor1/round1/skip)", group="X")
        # B8b / A10b
        for pre, nm in (("B8B", "B8b"), ("A10B", "A10b")):
            gl(f"{pre}_FIRST_EVAL", "hms", T0, T1, label=f"{nm}: 첫 평가 시각", group=nm)
            gl(f"{pre}_LAST_EVAL", "hms", T0, T1, label=f"{nm}: 마지막 평가 시각", group=nm)
            gl(f"{pre}_GAP_HOLD_SEC", "int", 0, 1800, label=f"{nm}: 표본 공백 보류(초, 0=미사용)", group=nm)
            gl(f"{pre}_SLOT_LAG_SEC", "int", 10, 1800, label=f"{nm}: 평가 지연 허용(초)", group=nm)
            gl(f"{pre}_HOLD_ON_LATE_OPEN", "bool", label=f"{nm}: 시초 누락일 신호 보류", group=nm)
        # S4
        gl("S4_INTERVAL_MIN", "int", 1, 120, label="S4: 판단 간격(분)", group="S4")
        gl("S4_WINDOW_MIN", "int", 5, 120, label="S4: 일치율 관찰창(분)", group="S4")
        gl("S4_THRESHOLD", "float", 0.0, 1.0, label="S4: 리더 최소 일치율", group="S4")
        gl("S4_FIRST_EVAL", "hms", T0, T1, label="S4: 첫 평가 시각", group="S4")
        gl("S4_LAST_ENTRY", "hms", T0, T1, label="S4: 신규 진입 마감 시각", group="S4")
        gl("S4_GAP_HOLD_SEC", "int", 0, 1800, label="S4: 표본 공백 보류(초)", group="S4")
        gl("S4_SLOT_LAG_SEC", "int", 10, 1800, label="S4: 평가 지연 허용(초)", group="S4")
        gl("S4_HOLD_ON_LATE_OPEN", "bool", label="S4: 시초 누락일 신호 보류", group="S4")
        # S5U / 지수반등
        gl("S5U_REARM_AFTER_EXIT", "bool", label="S5U: 청산 후 저점 재설정", group="S5U")
        gl("S5U_LAST_ENTRY", "hms", T0, T1, label="S5U: 신규 진입 마감 시각", group="S5U")
        gl("IDX_MOMENTUM_REARM_AFTER_EXIT", "bool", label="지수반등: 청산 후 저점 재설정", group="지수반등")
        # A8
        gl("A8_INTERVAL_MIN", "int", 1, 120, label="A8: 판단 간격(분)", group="A8")
        gl("A8_FIRST_EVAL", "hms", T0, T1, label="A8: 첫 평가 시각", group="A8")
        gl("A8_LAST_EVAL", "hms", T0, T1, label="A8: 마지막 평가 시각", group="A8")
        gl("A8_STOP_PCT", "float", 0.05, 10.0, label="A8: 손절폭(%)", group="A8")
        gl("A8_GAP_HOLD_SEC", "int", 0, 1800, label="A8: 표본 공백 보류(초)", group="A8")
        gl("A8_SLOT_LAG_SEC", "int", 10, 1800, label="A8: 평가 지연 허용(초)", group="A8")
        # A7a
        gl("A7A_INTERVAL_MIN", "int", 1, 120, label="A7a: 판단 간격(분)", group="A7a")
        gl("A7A_FIRST_EVAL", "hms", T0, T1, label="A7a: 첫 평가 시각", group="A7a")
        gl("A7A_LAST_EVAL", "hms", T0, T1, label="A7a: 마지막 평가 시각", group="A7a")
        gl("A7A_GAP_HOLD_SEC", "int", 0, 1800, label="A7a: 표본 공백 보류(초)", group="A7a")
        gl("A7A_SLOT_LAG_SEC", "int", 10, 1800, label="A7a: 평가 지연 허용(초)", group="A7a")
        gl("A7A_BOOST_Z", "float", 0.0, 5.0, label="A7a: 확신 구간 z 기준", group="A7a")
        gl("A7A_Z_WINDOW", "int", 15, 240, label="A7a: z 관찰 길이(분)", group="A7a")
        gl("A7A_Z_MIN_N", "int", 5, 120, label="A7a: z 최소 표본 수", group="A7a")
        gl("A7A_BOOST_MULT", "int", 1, 5, label="A7a: 확신 구간 진입 배수(1=끔)", group="A7a")
        # V 계열 공통
        gl("V_INTERVAL_MIN", "int", 1, 120, label="V: 기본 판단 간격(분)", group="V")
        gl("V_FIRST_EVAL", "hms", T0, T1, label="V: 기본 첫 평가 시각", group="V")
        gl("V_GAP_HOLD_SEC", "int", 0, 1800, label="V계열: 표본 공백 보류(초)", group="V")
        gl("V_SLOT_LAG_SEC", "int", 10, 1800, label="V계열: 평가 지연 허용(초)", group="V")
        gl("SWPC_GATE_SCALE", "float", 0.0, 1.0, label="SW PC게이트: 충돌일 SW 비중 배수(0=그날 SW 생략)", group="SW게이트")      # ⭐ 2026-11-22
        gl("SWPC_GATE_W", "int", 10, 120, label="SW PC게이트: 개인 순매수 관찰 길이(분)", group="SW게이트")
        # V 계열 전략별(V_VARIANTS: vh9/vh11/s4p/s6/a2/a4/a7b/a8n/a8p/X 9종). 키 형식 \"<전략키>.<항목>\"
        for vid, spec in V_VARIANTS.items():
            nm = STRATEGY_NAME.get(vid, vid)
            dc(f"{vid}.interval", "V_VARIANTS_" + vid, "interval", "int", 1, 120, f"{nm}: 기본 간격(분)", vid)
            dc(f"{vid}.first_eval", "V_VARIANTS_" + vid, "first_eval", "hms", T0, T1, f"{nm}: 첫 평가 시각", vid)
            dc(f"{vid}.last_eval", "V_VARIANTS_" + vid, "last_eval", "hms", T0, T1, f"{nm}: 마지막 평가 시각", vid)
            dc(f"{vid}.h9", "V_VARIANTS_" + vid, "h9", "bool", None, None, f"{nm}: 반대 신호 시 청산만(H9)", vid)
            if spec.get("kind") in ("s4", "s6"):
                dc(f"{vid}.window", "V_VARIANTS_" + vid, "window", "int", 5, 120, f"{nm}: 일치율 관찰창(분)", vid)
                dc(f"{vid}.threshold", "V_VARIANTS_" + vid, "threshold", "float", 0.0, 1.0, f"{nm}: 리더 최소 일치율", vid)
            if spec.get("kind") == "pcf":      # ⭐ 2026-11-20: 개인반대 - 관찰 길이/상관 기준/최소 보유/손실한도(on/off)
                dc(f"{vid}.sig_window", "V_VARIANTS_" + vid, "sig_window", "int", 5, 120, f"{nm}: 개인 수급 관찰 길이(분)", vid)
                dc(f"{vid}.corr_window", "V_VARIANTS_" + vid, "corr_window", "int", 5, 120, f"{nm}: 지수-개인 상관 관찰 길이(분)", vid)
                dc(f"{vid}.corr_max", "V_VARIANTS_" + vid, "corr_max", "float", -1.0, 1.0, f"{nm}: 상관계수가 이 값 초과면 신규 진입 중지", vid)
                dc(f"{vid}.min_hold_min", "V_VARIANTS_" + vid, "min_hold_min", "int", 0, 390, f"{nm}: 최소 보유시간(분, 0=끔)", vid)
                dc(f"{vid}.loss_on", "V_VARIANTS_" + vid, "loss_on", "bool", None, None, f"{nm}: 일 손실한도 사용(on/off)", vid)
                dc(f"{vid}.loss_limit_pct", "V_VARIANTS_" + vid, "loss_limit_pct", "float", 0.0, 20.0, f"{nm}: 일 손실한도(1회 진입금액 대비 %, 1.5=150bp)", vid)
                dc(f"{vid}.mom_match", "V_VARIANTS_" + vid, "mom_match", "bool", None, None, f"{nm}: 지수 모멘텀 일치일 때만 진입·전환(on/off)", vid)
                dc(f"{vid}.mom_window", "V_VARIANTS_" + vid, "mom_window", "int", 0, 120, f"{nm}: 지수 모멘텀 관찰 길이(분, 0=개인 수급 관찰 길이와 같음)", vid)
            if spec.get("kind") == "pce":      # ⭐ 2026-11-21: 개인반대 앙상블 - 손실한도/수량 조절 임계/모멘텀 일치(9설정 격자 W·L 은 코드 상수 grid_w·grid_l)
                dc(f"{vid}.loss_on", "V_VARIANTS_" + vid, "loss_on", "bool", None, None, f"{nm}: 일 손실한도 사용(on/off)", vid)
                dc(f"{vid}.loss_limit_pct", "V_VARIANTS_" + vid, "loss_limit_pct", "float", 0.0, 20.0, f"{nm}: 일 손실한도(1회 진입금액 대비 %, 1.5=150bp)", vid)
                dc(f"{vid}.rebal_min_frac", "V_VARIANTS_" + vid, "rebal_min_frac", "float", 0.0, 1.0, f"{nm}: 수량 조절 최소 변화(고정수량 대비 비율, 0.1=10%)", vid)
                dc(f"{vid}.hold_min", "V_VARIANTS_" + vid, "hold_min", "int", 0, 390, f"{nm}: 설정별 최소 보유시간(분, 진입 후 이 시간 안에는 그 설정의 반대 신호 전환 보류, 0=끔)", vid)
                dc(f"{vid}.mom_match", "V_VARIANTS_" + vid, "mom_match", "bool", None, None, f"{nm}: 지수 모멘텀 일치일 때만 진입·전환(on/off)", vid)
                dc(f"{vid}.mom_window", "V_VARIANTS_" + vid, "mom_window", "int", 0, 120, f"{nm}: 지수 모멘텀 관찰 길이(분, 0=개인 수급 관찰 길이와 같음)", vid)
                if spec.get("pce_mode") == "stop":
                    dc(f"{vid}.corr_max", "V_VARIANTS_" + vid, "corr_max", "float", -1.0, 1.0, f"{nm}: 상관계수가 이 값 초과면 그 설정의 신규 진입·전환 중지", vid)
            if spec.get("kind") == "cn":      # ⭐ 2026-10-30: 합의 전략의 표 수/확인 시간/손실 후 표 수를 대시보드 '고정값 설정'에서 바꾼다(바뀐 값은 다음 거래일부터)
                _cn_n = len(spec["subs"]); _cn_nm = spec.get("short") or nm      # 라벨은 짧은 이름(전략 이름에 박힌 "N표이상"은 값을 바꾸면 사실과 달라진다)
                dc(f"{vid}.min_agree", "V_VARIANTS_" + vid, "min_agree", "int", 1, _cn_n, f"{_cn_nm}: 합의 필요 표 수(하위 {_cn_n}종 중)", vid)
                dc(f"{vid}.confirm", "V_VARIANTS_" + vid, "confirm", "int", 1, 5, f"{_cn_nm}: 새 방향 확인 시간(분, 1=즉시)", vid)
                if spec.get("cx"):          # ⭐ 2026-10-31: 분산 전략의 청산 필터·재진입·손실한도·비중
                    dc(f"{vid}.peak_dd_pct", "V_VARIANTS_" + vid, "peak_dd_pct", "float", 0.0, 10.0, f"{_cn_nm}: 고점/저점 이격 청산(%, 0=끔)", vid)
                    dc(f"{vid}.rev_mom_pct", "V_VARIANTS_" + vid, "rev_mom_pct", "float", 0.0, 10.0, f"{_cn_nm}: 역모멘텀 청산 기준(%, 0=끔)", vid)
                    dc(f"{vid}.rev_mom_min", "V_VARIANTS_" + vid, "rev_mom_min", "int", 1, 120, f"{_cn_nm}: 역모멘텀 관찰 길이(분)", vid)
                    dc(f"{vid}.cooldown_min", "V_VARIANTS_" + vid, "cooldown_min", "int", 0, 120, f"{_cn_nm}: 필터 청산 후 재진입 대기(분)", vid)
                    dc(f"{vid}.loss_limit_pct", "V_VARIANTS_" + vid, "loss_limit_pct", "float", 0.0, 20.0, f"{_cn_nm}: 당일 손실한도(1회 진입금액 대비 %, 0=끔)", vid)
                    dc(f"{vid}.qty_mult", "V_VARIANTS_" + vid, "qty_mult", "float", 0.05, 1.0, f"{_cn_nm}: 진입 수량 비중(고정수량 대비)", vid)
                add(f"{vid}.min_agree_after_loss", "int",
                    (lambda d=vid: int(globals()["V_VARIANTS_" + d].get("min_agree_after_loss") or 0)),
                    (lambda v, d=vid: globals()["V_VARIANTS_" + d].__setitem__("min_agree_after_loss", int(v))),
                    0, _cn_n, None, f"{_cn_nm}: 당일 손실 후 필요 표 수(0=끔)", vid)
            if spec.get("ramp"):          # ⭐ 2026-11-22: 시작시각 3분할 진입 - 사용 여부 / 단계별 시각·비중(바뀐 값은 다음 거래일부터)
                _rp_nm = spec.get("short") or nm
                dc(f"{vid}.ramp_on", "V_VARIANTS_" + vid, "ramp_on", "bool", None, None, f"{_rp_nm}: 분할 진입 사용(끄면 09:50부터 전량 진입)", vid)
                for _ri in range(len(spec["ramp"])):
                    add(f"{vid}.ramp_t{_ri + 1}", "hms",
                        (lambda d=vid, i=_ri: globals()["V_VARIANTS_" + d]["ramp"][i][0]),
                        (lambda v, d=vid, i=_ri: _ramp_set(d, i, 0, v)),
                        T0, T1, None, f"{_rp_nm}: 분할 {_ri + 1}단계 시각", vid)
                    add(f"{vid}.ramp_f{_ri + 1}", "float",
                        (lambda d=vid, i=_ri: float(globals()["V_VARIANTS_" + d]["ramp"][i][1])),
                        (lambda v, d=vid, i=_ri: _ramp_set(d, i, 1, float(v))),
                        0.05, 1.0, None, f"{_rp_nm}: 분할 {_ri + 1}단계 비중(고정수량 대비, 마지막 단계는 1.0)", vid)
        _TUNING_REG = reg
        return reg


def _tuning_coerce(spec: dict, v):
    """항목 검증: 유효하면 정규화한 값, 아니면 None."""
    k = spec["kind"]
    if k == "bool":
        return v if isinstance(v, bool) else None
    if k == "enum":
        return v if (isinstance(v, str) and v in spec["choices"]) else None
    if k == "hms":
        m = _HMS_RE.match(v) if isinstance(v, str) else None
        if not m:
            return None
        out = f"{int(m.group(1)):02d}:{m.group(2)}:{m.group(3) or '00'}"
        if (spec["lo"] and out < spec["lo"]) or (spec["hi"] and out > spec["hi"]):
            return None
        return out
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v) or (spec["lo"] is not None and v < spec["lo"]) or (spec["hi"] is not None and v > spec["hi"]):
            return None
        if k == "int":
            return int(v) if int(v) == v else None
        return float(v)
    except (OverflowError, ValueError):
        return None


def _sanitize_tuning(raw, source: str = "dashboard") -> dict:
    """{키: 값} 에서 레지스트리에 있고 범위 안인 것만 남긴다(나머지는 1회 경고 후 버림)."""
    out = {}
    if not isinstance(raw, dict):
        return out
    reg = _tuning_registry()
    for k, v in raw.items():
        spec = reg.get(k)
        if spec is None:
            if not str(k).startswith("_") and (source, k) not in _tuning_warned:
                _tuning_warned.add((source, k))
                logger.warning(f"[튜닝] 알 수 없는 설정 키 무시({source}): {k}")
            continue
        cv = _tuning_coerce(spec, v)
        if cv is None:
            if (source, k, repr(v)) not in _tuning_warned:
                _tuning_warned.add((source, k, repr(v)))
                logger.warning(f"[튜닝] {k}={v!r} 값이 범위/형식을 벗어나 기본값 사용({source})")
            continue
        out[k] = cv
    return out


def _tuning_template() -> dict:
    reg = _tuning_registry()
    out = {"_설명": "여기서 바꾼 값만 적용됩니다(지우면 기본값). 대시보드 tuning 이 있으면 그 값이 우선. 바뀐 값은 다음 거래일부터 반영(장중 고정). 키별 범위는 코드의 _tuning_registry 참조."}
    for k, spec in reg.items():
        out[k] = spec["default"]
    return out


def _tuning_file_values() -> dict:
    """strategy_tuning.json 의 검증된 값(5초마다 수정시각 확인). 파일이 없으면 기본값 견본을 만들어 둔다."""
    c = _tuning_file_cache
    now = time.time()
    if now - c["checked"] < TUNING_FILE_CHECK_SEC:
        return c["vals"]
    c["checked"] = now
    try:
        if not os.path.exists(TUNING_FILE):
            try:
                _atomic_write_json(TUNING_FILE, _tuning_template(), ensure_ascii=False, indent=1)
                logger.info(f"[튜닝] 설정 견본 생성: {TUNING_FILE}")
            except Exception as e:
                logger.warning(f"[튜닝] 견본 생성 실패(무시): {e}")
            c["stamp"], c["vals"] = None, {}
            return c["vals"]
        st = os.stat(TUNING_FILE)
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp != c["stamp"]:
            with open(TUNING_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            reg = _tuning_registry()
            vals = _sanitize_tuning(raw, "file")
            c["vals"] = {k: v for k, v in vals.items() if v != reg[k]["default"]}
            c["stamp"] = stamp
    except Exception as e:
        if ("file-read", str(e)) not in _tuning_warned:
            _tuning_warned.add(("file-read", str(e)))
            logger.warning(f"[튜닝] strategy_tuning.json 읽기 실패(이전 값/기본값 사용): {e}")
    return c["vals"]


def _tuning_overrides(cfg: dict) -> dict:
    reg = _tuning_registry()
    ov = dict(_tuning_file_values())
    dash = _sanitize_tuning((cfg or {}).get("tuning"), "dashboard")
    ov.update(dash)
    return {k: v for k, v in ov.items() if v != reg[k]["default"]}


def _tuning_freeze(ov: dict) -> dict:
    """전략별 파라미터와 같은 하루 고정 규칙(08:50 이후 첫 조회 값을 그날 내내)."""
    today = datetime.now(KST).date().isoformat()
    fz = _tuning_fz
    if not fz["loaded"]:
        fz["loaded"] = True
        try:
            if os.path.exists(TUNING_FROZEN_FILE):
                with open(TUNING_FROZEN_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict) and isinstance(raw.get("vals"), dict):
                    fz["day"], fz["vals"] = raw.get("day"), _sanitize_tuning(raw["vals"], "frozen")
        except Exception as e:
            logger.warning(f"[튜닝] 고정값 파일 읽기 실패(오늘 값으로 새로 고정): {e}")
    if fz["day"] != today:
        if datetime.now(KST).strftime("%H:%M") < PARAM_FREEZE_FROM_HHMM:
            return ov
        if _dashboard_recently_failed("strategy_settings"):
            return ov
        fz["vals"], fz["day"] = dict(ov), today
        try:
            _atomic_write_json(TUNING_FROZEN_FILE, {"day": today, "vals": fz["vals"]}, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"[튜닝] 고정값 저장 실패(메모리 고정은 유지): {e}")
        logger.info(f"[튜닝] {today} 설정 고정: {fz['vals'] if fz['vals'] else '(기본값만)'}")
    return fz["vals"]


DASHBOARD_TUNING_REGISTRY_URL = DASHBOARD_BASE_URL + "/api/tuning_registry"
_tuning_push_state = {"last": 0.0, "sig": None, "busy": False}
TUNING_PUSH_MIN_SEC = 20.0
TUNING_PUSH_RESEND_SEC = 600.0       # 내용이 같아도 10분마다 한 번은 다시 보낸다(대시보드 서버를 나중에 켰거나 재시작한 경우 대비)


def _tuning_registry_payload() -> dict:
    """대시보드 입력 화면용: 항목 목록(키/종류/범위/기본값/현재 적용값). 현재 적용값은 오늘 실제로 쓰는 값이다."""
    reg = _tuning_registry()
    items = []
    for k, sp in reg.items():
        try:
            cur = sp["get"]()
        except Exception:
            cur = sp["default"]
        items.append({"key": k, "kind": sp["kind"], "lo": sp["lo"], "hi": sp["hi"],
                      "choices": list(sp["choices"]) if sp["choices"] else None,
                      "label": sp["label"], "group": sp["group"], "default": sp["default"], "current": cur})
    return {"freeze_intraday": bool(FREEZE_TUNING_INTRADAY), "items": items}


def _push_tuning_registry(force: bool = False) -> None:
    """항목 목록을 대시보드 서버로 보낸다(실패해도 매매 무관). 내용이 같으면 보내지 않고, 너무 자주 보내지도 않는다."""
    st = _tuning_push_state
    if st["busy"]:
        return
    now = time.time()
    if not force and now - st["last"] < TUNING_PUSH_MIN_SEC:
        return
    if _dashboard_recently_failed("tuning_registry"):
        return
    st["busy"] = True
    try:
        payload = _tuning_registry_payload()
        sig = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        if not force and sig == st["sig"] and now - st.get("sent", 0.0) < TUNING_PUSH_RESEND_SEC:
            st["last"] = now
            return
        requests.post(DASHBOARD_TUNING_REGISTRY_URL, json=payload, headers=_DASHBOARD_AUTH_HEADERS, timeout=5)
        st["sig"], st["last"], st["sent"] = sig, now, now
    except Exception as e:
        _mark_dashboard_failed("tuning_registry")
        logger.debug(f"[튜닝] 대시보드 항목 목록 전송 실패(무시): {e}")
    finally:
        st["busy"] = False


def _push_tuning_registry_async(force: bool = False) -> None:
    st = _tuning_push_state
    if st["busy"] or (not force and time.time() - st["last"] < TUNING_PUSH_MIN_SEC):
        return          # 너무 이르면 스레드도 만들지 않는다
    threading.Thread(target=_push_tuning_registry, args=(force,), daemon=True, name="tuning-push").start()


def _apply_tuning(cfg: dict) -> None:
    """get_strategy_settings() 가 매번 부른다. 입력이 같으면 곧바로 돌아온다. 실패해도 매매에는 영향 없음(기본값 유지)."""
    global _tuning_sig
    _push_tuning_registry_async()      # 20초에 한 번 이하(내용이 같으면 10분에 한 번) - 대시보드 입력 화면의 목록/현재 적용값 갱신
    try:
        with _tuning_lock:
            reg = _tuning_registry()
            now = datetime.now(KST)
            file_vals = _tuning_file_values()
            sig = (repr((cfg or {}).get("tuning")), repr(sorted(file_vals.items())), now.date(),
                   now.strftime("%H:%M") >= PARAM_FREEZE_FROM_HHMM, _tuning_fz["day"])
            if sig == _tuning_sig:
                return
            ov = _tuning_overrides(cfg)
            if FREEZE_TUNING_INTRADAY:
                ov = _tuning_freeze(ov)
            changed = []
            for k, spec in reg.items():
                want = ov.get(k, spec["default"])
                if _tuning_cur.get(k, spec["default"]) != want:
                    spec["set"](want)
                    _tuning_cur[k] = want
                    changed.append(f"{k}={want}")
            if changed:
                logger.info("[튜닝] 적용: " + ", ".join(changed))
            _tuning_sig = (repr((cfg or {}).get("tuning")), repr(sorted(file_vals.items())), now.date(),
                           now.strftime("%H:%M") >= PARAM_FREEZE_FROM_HHMM, _tuning_fz["day"])
    except Exception as e:
        logger.warning(f"[튜닝] 적용 실패(기본값 유지): {e}")


def _scaled_qty(qty: int, mult: float) -> int:
    """고정수량 × 배수 → 주문수량. 0 이면 \\"줄일 수 없어 진입 건너뜀\\"(XF_CUT_QTY_MODE=skip 이고 배수<1 일 때만)."""
    raw = float(qty) * float(mult)
    q = int(raw + 0.5 + 1e-9) if XF_CUT_QTY_MODE == "round1" else int(raw + 1e-9)
    if q < 1:
        return 0 if (XF_CUT_QTY_MODE == "skip" and float(mult) < 1.0) else 1
    return q


_composite_ignored_warned = set()


def _warn_ignored_composite_params(cfg: dict) -> None:
    """합의/분산 조합 전략(kind=cn/c3: c7, c11, cmax, cmin, m7 ...)은 평가 시각·하위 전략 간격이 코드에 고정돼 있어
    (백테스트와 같은 규칙) strategy_params 의 start_time/params 가 적용되지 않는다(strategy_params.py 의 STRATEGY_IDS 에도 없음).
    대시보드 값과 실제 동작이 달라 오해하기 쉬우므로 값이 다른 경우 전략별로 1회 경고한다. 동작은 바꾸지 않는다."""
    try:
        sp_raw = cfg.get("strategy_params")
        if not isinstance(sp_raw, dict):
            return
        for sid, ent in sp_raw.items():
            spec = V_VARIANTS.get(sid)
            if not spec or spec.get("kind") not in ("cn", "c3") or not isinstance(ent, dict):
                continue
            st = _valid_hhmm(ent.get("start_time"), sid)
            fixed = str(spec["first_eval"])[:5]
            if st and st != fixed and sid not in _composite_ignored_warned:
                _composite_ignored_warned.add(sid)
                logger.warning(f"[설정] {sid} 은(는) 조합 전략이라 시작시각이 {fixed}로 고정입니다 - 설정의 start_time={st}는 적용되지 않습니다")
    except Exception:
        pass


def get_strategy_settings(force: bool = False) -> dict:
    """대시보드/캐시 설정에 "전략별 개별 설정 + 최적값"(strategy_params.py)을 덮어쓴 설정.
    덮어쓰는 키: interval_min_*, similarity_top_threshold, idx_momentum_*_pct, b8b_*, a10b_*, s4_*, s5u_*_pct,
    strategy_start({전략: "HH:MM"}), param_source({전략: optimal/manual/default}). 실패하면 원본 설정을 그대로 쓴다.
    ⭐ v5.26: 위 키들은 하루 단위로 고정된다(FREEZE_STRATEGY_PARAMS_INTRADAY)."""
    cfg = _get_strategy_settings_raw(force)
    _warn_ignored_composite_params(cfg)
    _apply_tuning(cfg)      # ⭐ 2026-10-25: 코드 고정값 설정화(대시보드 tuning / strategy_tuning.json) - 전략 상수에 반영
    if _sp is None:
        return cfg
    out = _sp.apply_overlay(cfg)
    if FREEZE_STRATEGY_PARAMS_INTRADAY:
        out = _apply_param_freeze(out)
    return out


_HHMM_RE = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$")
_bad_hhmm_warned = set()


def _valid_hhmm(st, sid: str = "") -> Optional[str]:
    """⭐ v5.25: "H:MM"/"HH:MM" 이면 "HH:MM"으로 정규화해 돌려주고, 아니면 None(1회 경고)."""
    if not st:
        return None
    m = _HHMM_RE.match(str(st))
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    if (sid, str(st)) not in _bad_hhmm_warned:
        _bad_hhmm_warned.add((sid, str(st)))
        logger.warning(f"[설정] 전략 시작시각 형식 오류({sid}={st!r}, HH:MM 필요) - 기본값을 사용합니다")
    return None


def _cfg_first_eval(cfg: dict, sid: str, default: str) -> str:
    """전략 sid 의 첫 평가 시각(HH:MM:SS). 전략별 시작시각 설정이 있으면 그것, 없으면(또는 형식 오류면) default."""
    st = _valid_hhmm((cfg.get("strategy_start") or {}).get(sid), sid)
    return f"{st}:00" if st else default


# 장중 체크 루프(intraday_trend_check_and_trade) 안에서 도는 전략들(b8b/a10b/s4 는 자기 평가 시각 틱이 따로 있다)
_INTRADAY_START_MODES = ("individual", "consensus", "pair", "similarity", "idx_momentum", "s5u")


def _mode_start_hhmm(cfg: dict, mode: str, day: date) -> str:
    """전략별 시작시각(없으면 대시보드 공통 시작시각) + 개장 순연일 보정."""
    st = _valid_hhmm((cfg.get("strategy_start") or {}).get(mode), mode) or get_intraday_start_time()
    return _shift_hhmm(st, _open_shift_sec(day.isoformat()))


def _mode_started(cfg: dict, mode: str, now: datetime) -> bool:
    return now.strftime("%H:%M") >= _mode_start_hhmm(cfg, mode, now.date())


def _fmt_amt(v) -> str:
    """순매수 금액 로그 포맷터. None(조회 실패/필드 없음)이면 '-', 그 외엔 천단위 콤마."""
    return "-" if v is None else f"{v:,}"


def trade_direction_desc(mode: str) -> str:
    return ("증가→KODEX200 / 감소→인버스" if mode == TRADE_DIRECTION_FOLLOW
            else "증가→인버스 / 감소→KODEX200")


V_MODE_DESC = {
    STRATEGY_MODE_S4P: "S4p 유사도 최고(60/60/0.60, 개인반전, 컷 없음, 10:20부터 60분마다)",
    STRATEGY_MODE_S6: "S6 외국인·기관 리더+가중(60/30/0.30, H11컷: 14:30 이후 신규 금지, 나머지 주체 같은 방향 수만큼 1~2배)",
    STRATEGY_MODE_A2: "A2 외국인 가속 추종(I=60, 이번 I분 증감 - 직전 I분 증감)",
    STRATEGY_MODE_A4: "A4 기타법인(잔차) 초과흐름 추종(I=5, 개인반전확인, H11컷: 14:30 이후 신규 금지)",
    STRATEGY_MODE_A7B: "A7b 기관 순수 매매 추종(I=60, H11컷: 14:30 이후 신규 금지)",
    STRATEGY_MODE_A8N: "A8n 가격중립 3주체 합성(I=60, 점수 = -개인+외국인+기관, 손절 없음)",
    STRATEGY_MODE_A8P: "A8p 가격중립 3주체 합성(I=10, 개인반전: 점수 = +개인+외국인+기관, 손절 없음)",
    "xs4a": "S4p 60/60/0.60 개인반전 + 비차익프로그램(역) 확인 증폭(우호 2배 / 비우호 0.5배)",
    "xa11": "A11 최대이상치 주체(I=60) + ETF 고저위치 확인 차단(고점 추격 신호 무시)",
    "xvb": "V 외+기 괴리역추세(I=10, 개인반전확인, H 변형 없음) + 비차익프로그램(역) 확인 차단",
    "xvc": "V 외+기 괴리역추세(I=10, 개인반전확인, H 변형 없음) + 비차익프로그램(역) 확인 증폭",
    "xs4b": "S4p 60/60/0.60 개인반전 + 호가폭 확인 통합(차단+방어+증폭)",
    "xs4c": "S4p 60/60/0.60 개인반전 + 선물 미결제약정 확인 통합(차단+방어+증폭)",
    "xs4d": "S4 60/60/0.60(개인반전 없음) + ETF 고저위치(역) 확인 방어(차단 + 보유 중 비우호면 즉시 청산)",
    "xs4e": "S4p 60/60/0.60 개인반전 + ETF 고저위치 확인 차단",
    "xvd": "V 외+기 괴리역추세(I=10, 개인반전확인, H 변형 없음) + 차익프로그램(역) 확인 차단",
    "a2a4v": "A2(I=60)+A4(I=5)+V(I=10) 중 2개 이상 같은 방향이면 진입 / 합의가 깨지면 즉시 청산(청산형, 14:30 이후 신호 반영 없음)",
    "c6": "VH11·S6·A2·A4·B8b·A11(고저위치차단) 6종 중 2개 이상 같은 방향이면 진입 / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지) / 당일 실현손익이 마이너스면 이후 진입은 3표 이상",
    "c13": "VH11·S4p·S6·A2·A4·A7b·A8p·A8·B8b·A10b·S4·A7a·A11 13종 중 2개 이상 같은 방향이면 진입 / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "c7": "S6·A2·A4·A7b·A8·A8p·B8b 7종 중 2개 이상 같은 방향이면 진입 / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "c11": "VH11·S6·A2·A4·A7b·A8p·A8·B8b·A10b·A11 10종(c13에서 S4·S4p·A7a 제외) 중 2개 이상 같은 방향이면 진입 / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "c5": "A2·A4·A7b·A7a·B8b 5종 중 3개 이상 같은 방향이면 진입(표 수는 고정값 설정에서 변경 가능) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "cmax": "A2·A4·A7b·A8·B8b 5종 중 2개 이상 같은 방향이면 진입(수익극대화 조합, 표 수는 고정값 설정에서 변경 가능) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "cb3": "매일 직전까지의 성적으로 고른 6종(상승 전용 2 + 하락 전용 2 + 양쪽 2) 중 3개 이상 같은 방향이면 진입(롱은 하락 전용 1종 이상이 롱일 때만, 지수가 시가 위면 면제) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지). 선정은 장 마감 후 갱신되며 없으면 무포지션",
    "swc": "SW 10시 스위치 C7 레그: 10:00 지수(시가 대비)로 상승/하락/데드존(±0.3%)을 판정 → 상승·하락이면 합의7 레그(절반 수량), 데드존이면 합의7 단독(레그 수량 x2). 합의7 = S6·A2·A4·A7b·A8·A8p·B8b 2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인(10:00부터 평가, 15:19까지)",
    "swx": "SW C7 교체 전환 레그: 상승 판정이면 A7b / 하락 판정이면 A8p 의 유지 방향을 10:00 에 넘겨받아 따름(절반 수량, 합의·확인 없음). 데드존이면 이 레그는 쉬고 C7 레그가 전액",
    "cc1": "A7a(I45)·A2(I45)·A11(고저위치 차단)·S6(60/30/0.30)·A4(I10) 5종 중 2개 이상 같은 방향이면 진입(리포트 종합 순위 조합 1위) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지). 시작시각 3분할: 10:00 전 진입 없음, 10:00 고정수량 1/3 → 10:05 2/3 → 10:10 전량(CC1_RAMP). 35거래일 표본에서 고른 조합이라 가상매매로 먼저 확인할 것",
    "sw1c": "SW 5종1위 교체 - 5종1위 레그: 10:00 지수(시가 대비)로 상승/하락/데드존(±0.3%)을 판정 → 상승·하락이면 5종1위 레그(절반 수량), 데드존이면 5종1위 단독(레그 수량 x2). 5종1위 = A7a·A2(I45)·A11·S6·A4(I10) 2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인(10:00부터 평가, 15:19까지). 기본 SW 의 C7 레그 자리를 5종1위로 바꾼 것",
    "sw1x": "SW 5종1위 교체 - 전환 레그: 상승 판정이면 A7b / 하락 판정이면 A8p 의 유지 방향을 10:00 에 넘겨받아 따름(절반 수량, 합의·확인 없음). 데드존이면 이 레그는 쉬고 5종1위 레그가 전액. 기본 SW 의 전환 레그(swx)와 같은 규칙이고 원장만 따로 둔다",
    "cc2": "A2(I45)·A10b(I5·2표 일치)·A11(고저위치 차단)·S6(60/60/0.30)·A4(I60)·S6(60/30/0.30)·A4(I10) 7종 중 3개 이상 같은 방향이면 진입(리포트 종합 순위 조합 2위) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지). 35거래일 표본에서 고른 조합이라 가상매매로 먼저 확인할 것",
    "top4": "조합 순위 4종 1위: A11(고저위치 차단)·S6(60/30/0.30)·A2(I45)·A4(I10) 4종 중 2개 이상 같은 방향이면 진입(리포트 cons-split v1.13.81) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지). 시작시각 3분할: 10:00 전 진입 없음, 10:00 고정수량 1/3 → 10:05 2/3 → 10:10 전량(TOP4_RAMP). 37거래일 표본에서 고른 순위라 가상매매로 먼저 확인할 것",
    "cc3": "A2(I45)·A11(고저위치 차단)·S6(60/60/0.30) 3종 중 2개 이상 같은 방향이면 진입(리포트 cons-split v1.13.73 종합 순위 조합 1위) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지). 시작시각 3분할: 10:00 전 진입 없음, 10:00 고정수량 1/3 → 10:05 2/3 → 10:10 전량(CC3_RAMP). 35거래일 표본에서 고른 조합이라 가상매매로 먼저 확인할 것",
    "sw2c": "SW 5종2위 교체 - 5종2위 레그: 10:00 지수(시가 대비)로 상승/하락/데드존(±0.3%)을 판정 → 상승·하락이면 5종2위 레그(절반 수량), 데드존이면 5종2위 단독(레그 수량 x2). 5종2위 = A2(I45)·A10b(I5·2표)·A11·S6(60/60/0.30)·A4(I60)·S6·A4(I10) 3표 이상·합의 소멸 즉시 청산·새 방향 2분 확인(10:00부터 평가, 15:19까지). 기본 SW 의 C7 레그 자리를 5종2위로 바꾼 것",
    "sw3c": "SW 3종1위 교체 - 3종1위 레그: 10:00 지수(시가 대비)로 상승/하락/데드존(±0.3%)을 판정 → 상승·하락이면 3종1위 레그(절반 수량), 데드존이면 3종1위 단독(레그 수량 x2). 3종1위 = A2(I45)·A11·S6(60/60/0.30) 2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인(10:00부터 평가, 15:19까지). 기본 SW 의 C7 레그 자리를 3종1위로 바꾼 것",
    "sw2x": "SW 5종2위 교체 - 전환 레그: 상승 판정이면 A7b / 하락 판정이면 A8p 의 유지 방향을 10:00 에 넘겨받아 따름(절반 수량, 합의·확인 없음). 데드존이면 이 레그는 쉬고 5종2위 레그가 전액. 기본 SW 의 전환 레그(swx)와 같은 규칙이고 원장만 따로 둔다",
    "sw3x": "SW 3종1위 교체 - 전환 레그: 상승 판정이면 A7b / 하락 판정이면 A8p 의 유지 방향을 10:00 에 넘겨받아 따름(절반 수량, 합의·확인 없음). 데드존이면 이 레그는 쉬고 3종1위 레그가 전액. 기본 SW 의 전환 레그(swx)와 같은 규칙이고 원장만 따로 둔다",
    "sw4c": "SW 4종1위 교체 - 4종1위 레그: 10:00 지수(시가 대비)로 상승/하락/데드존(±0.3%)을 판정 → 상승·하락이면 4종1위 레그(절반 수량), 데드존이면 4종1위 단독(레그 수량 x2). 4종1위 = A11·S6(60/30/0.30)·A2(I45)·A4(I10) 2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인(10:00부터 평가, 15:19까지). 기본 SW 의 C7 레그 자리를 4종1위로 바꾼 것",
    "sw4x": "SW 4종1위 교체 - 전환 레그: 상승 판정이면 A7b / 하락 판정이면 A8p 의 유지 방향을 10:00 에 넘겨받아 따름(절반 수량, 합의·확인 없음). 데드존이면 이 레그는 쉬고 4종1위 레그가 전액. 기본 SW 의 전환 레그(swx)와 같은 규칙이고 원장만 따로 둔다",
    "cmin": "A4·A7b·A11·B8b 4종 중 3개 이상 같은 방향이면 진입(손실최소화 조합, 표 수는 고정값 설정에서 변경 가능) / 합의가 깨지면 즉시 청산 / 새 방향은 2분 연속 확인 후 진입(매분 평가, 15:19까지)",
    "m7": "분산7 = 합의7(S6·A2·A4·A7b·A8·A8p·B8b 2표 이상, 새 방향 2분 확인, 합의 소멸 즉시 청산) / 청산 필터(지수 고점·저점 대비 1.5% 이격, 최근 20분 역방향 1.25%) / 필터 청산 후 10분 뒤 재진입 / 당일 실현손실 -2% 이면 신규 진입 중지 / 수량은 고정수량의 1/3",
    "m11": "분산11 = 합의10(10종 중 2표 이상, 새 방향 2분 확인, 합의 소멸 즉시 청산) / 청산 필터(지수 고점·저점 대비 1.5% 이격, 최근 20분 역방향 1.25%) / 필터 청산 후 10분 뒤 재진입 / 당일 실현손실 -2% 이면 신규 진입 중지 / 수량은 고정수량의 1/3",
    "m5": "분산5 = 합의5(A2·A4·A7b·A7a·B8b 5종 중 3표 이상, 새 방향 2분 확인, 합의 소멸 즉시 청산) / 청산 필터(지수 고점·저점 대비 1.5% 이격, 최근 20분 역방향 1.25%) / 필터 청산 후 10분 뒤 재진입 / 당일 실현손실 -2% 이면 신규 진입 중지 / 수량은 고정수량의 1/3",
}

# ⭐ 2026-11-14 신규: SW 변형 설명(레그별)
for _sn, _sl, _sh, _sd in SWV_DEFS:
    if _sn not in SWV_X_ONLY:
        V_MODE_DESC[f"sw{_sn}c"] = (f"SW {_sl} C7 레그: {_sd}. C7 레그 = 합의7(S6·A2·A4·A7b·A8·A8p·B8b 2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인). "
                                    "레그 수량 = 이 전략의 수량 설정값(상승·하락 판정이면 x1, C7 단독이면 x2" + (", 09:50~10:00 풀 비중 x2 → 10:00 에 절반 부분 청산)" if _sh else ")") + ". 위험관리 미적용")
    V_MODE_DESC[f"sw{_sn}x"] = (f"SW {_sl} 전환 레그: {_sd}. 전환 레그 = 10:00 에 정해진 A7b(상승)/A8p(하락)의 유지 방향을 넘겨받아 이후 변경만 따름(합의·확인 없음). "
                                "수량 = 이 전략의 수량 설정값(2레그면 x1, 단독이면 x2). 위험관리 미적용")
for _gk in ("swpgc", "swpgx", "swpghc", "swpghx"):      # ⭐ 2026-11-22: 게이트 키는 충돌일 비중 배수를 덧붙여 안내
    V_MODE_DESC[_gk] += " [충돌일: 위 수량 x SWPC_GATE_SCALE(고정값 설정 'SW게이트', 기본 0.5, 0=생략)]"
V_MODE_DESC["pcf"] = ("개인지수: 직전 30분 개인 순매수가 늘면 인버스 / 줄면 KODEX200, 10분마다(09:50~15:19) 평가, 최소 보유 30분. "
                     "지수 직전 30분 등락 방향이 개인 반대 신호와 같을 때만 신규 진입·전환(다르면 보유 유지, 설정 mom_match). "
                     "직전 30분 지수·개인 누적 순매수 상관계수가 0 초과면 신규 진입·반대 전환을 중지하고 기존 포지션은 유지, 0 이하면 재개. 일 손실한도 150bp(on/off)")
_PCE_DESC_COMMON = ("개인 수급 관찰 W(30·45·60분) x 지수-개인 상관 관찰 L(20·30·45분) 9설정이 각자 직전 W분 개인 순매수 증가→인버스 / 감소→KODEX200 을 10분마다(09:50~15:19) 평가하고, "
                    "9설정 (포지션 x 비중)의 평균 = 순노출로 매매합니다. 순노출 > 0 이면 KODEX200, < 0 이면 인버스, 수량 = 고정수량 x |순노출|(순노출이 바뀌면 같은 방향 안에서도 부분 청산/추가 매수). 15:25 전량청산. "
                    "일 손실한도 1.5%(on/off). 36일 표본에서 사후에 고른 조합이라 가상매매로 먼저 확인하세요")
V_MODE_DESC["pce"] = "개인반대 앙상블(상관 필터 없음, 비중 1): " + _PCE_DESC_COMMON
V_MODE_DESC["pcs"] = "개인반대 앙상블+중지: 설정마다 직전 L분 지수·개인 상관이 0 초과(또는 계산 불가)면 그 설정은 신규 진입·전환을 멈추고 보유를 유지합니다. " + _PCE_DESC_COMMON
V_MODE_DESC["pcw"] = "개인반대 앙상블+비례: 설정마다 진입·전환 시점의 비중을 clip(-상관, 0, 1)로 정하고 보유 중에는 고정합니다(상관 계산 불가면 0). " + _PCE_DESC_COMMON
_PCM_DESC_COMMON = ("개인 반대 신호(직전 W분 개인 순매수 증가→인버스 / 감소→KODEX200)가 지수 직전 W분 등락 방향과 같을 때만 신규 진입·전환(다르면 보유 유지)하는 '지수 모멘텀 일치'를 켠 앙상블입니다. "
                    "설정마다 진입 슬롯부터 최소 보유 30분(hold_min) 안에는 반대 신호 전환을 보류합니다. 설정별 (포지션)의 평균 = 순노출로 매매하며 순노출 > 0 이면 KODEX200, < 0 이면 인버스, 수량 = 고정수량 x |순노출|(순노출이 바뀌면 같은 방향 안에서도 부분 청산/추가 매수). 10분마다(09:50~15:19) 평가, 15:25 전량청산, 일 손실한도 1.5%(on/off). "
                    "리포트 cons_split v1.13.84 후보이며 38거래일(하락장) 표본에서 사후에 고른 조합이라 가상매매로 새 거래일 20일 이상 확인한 뒤 실매매로 전환하세요")
V_MODE_DESC["pcm"] = "개인반대 앙상블+일치(W 30·45·60분 3설정, 상관 필터 없음): " + _PCM_DESC_COMMON
V_MODE_DESC["pcn"] = "개인반대 앙상블+일치+중지(W 30·45·60분 3설정, 설정마다 직전 30분 지수·개인 상관이 0 초과(또는 계산 불가)면 그 설정은 신규 진입·전환 중지·보유 유지): " + _PCM_DESC_COMMON
V_MODE_DESC["pc8"] = "개인반대 8창 앙상블+일치(W 30·40·45·50·55·60·65·70분 8설정, 상관 필터 없음): " + _PCM_DESC_COMMON
V_MODE_DESC[SWV_PRE_KEY] = ("SW 사전C7: 09:50 에 합의7(2표·2분 확인)을 풀 비중(수량 x2)으로 운용하다 10:00 에 전량 청산(그 뒤 신규 진입 없음). "
                            "리포트의 \"사전C7 + SW 변형\"(sw_p·ki_p·kf_p·kix_p·kfx_p)은 이 전략을 해당 변형과 함께 켜서 재현한다(사전C7 구간 손익은 변형과 무관하게 같음)")


def strategy_mode_desc(mode: str) -> str:
    if mode == STRATEGY_MODE_INDIVIDUAL:
        return "개별매매(선택한 주체가 각자 독립적으로 매매)"
    if mode == STRATEGY_MODE_PAIR:
        return "2개 조합(수동 선택한 2개 주체가 같은 방향일 때만 매매)"
    if mode == STRATEGY_MODE_SIMILARITY:
        return "유사도 최고(자동, 지수와 방향 일치율이 가장 높은 주체로 자동 전환하며 매매)"
    if mode == STRATEGY_MODE_IDX_MOMENTUM:
        return "지수반등(코스피 지수 가격만 보고 인버스만 매매)"
    if mode == STRATEGY_MODE_B8B:
        return "B8b 일중범위 돌파 + 3주체 투표(2표 이상)"
    if mode == STRATEGY_MODE_A10B:
        return "A10b 신고·신저 근접 + 3표 중 2표 일치"
    if mode == STRATEGY_MODE_S4:
        return "S4 유사도 최고(60/30/0.50, 개인반전, 14:30 이후 신규 금지)"
    if mode == STRATEGY_MODE_S5U:
        return "S5U 시가 기준 분기(시가 아래=S5 인버스 반등, 시가 위=S5R 롱 반등+손절)"
    if mode == STRATEGY_MODE_A8:
        return "A8 가격중립 3주체 합성(I=60, 점수 = -개인+외국인+기관, H10 손절 -0.8% + 재진입 금지)"
    if mode == STRATEGY_MODE_A7A:
        return "A7a 외국인 순수 매매 추종(I=45, 개인반전확인, H12강도 2배 진입)"
    if mode == STRATEGY_MODE_AMOM:
        return "A 모멘텀 전환: 기준시각 T0 의 KODEX200 대비 모멘텀 < 0 → 인버스, ≥ K → KODEX200, 사이는 유지(지수필터 ON 이면 지수 < 전일종가일 때 KODEX200 금지, 기본 A2 = 09:30/3분/0.2%/ON)"
    if mode == STRATEGY_MODE_S15:
        return "조합4개: 1.개외기/수급·2.개반외기/수급·3.개반/수급·A1 균등 4분할(30분 평가, 기본 09:30~15:00 · 시작시각은 대시보드 설정, 레그별 최소보유 · 3.개반/수급 한도 200bp, 레그당 고정수량×0.25)"
    if mode == STRATEGY_MODE_VH9:
        return "V 외국인+기관 합 vs 지수 괴리 역추세(I=10, 개인반전확인, H9청산: 반대 신호는 청산만 하고 다음 평가에서 재진입)"
    if mode == STRATEGY_MODE_VH11:
        return "V 외국인+기관 합 vs 지수 괴리 역추세(I=10, 개인반전확인, H11컷: 14:30 이후 신규 금지)"
    if mode in V_MODE_DESC:
        return V_MODE_DESC[mode]
    return "다수결(개인/외국인/기관 3개 중 2개 이상 같은 방향일 때만 매매)"



# 매매 로직이 몰리는 시간대(HH:MM)는 대시보드 하트비트가 API 호출을 경합하지 않도록 스킵
DASHBOARD_SKIP_WINDOWS = [
    # ⭐⭐ 2026-08-XX: 매수도 08:40에 매도와 함께 제출하도록 변경(overnight_morning_exit 통합)됨에 따라
    # 기존 두 창(08:29~08:56, 08:59~09:11)을 하나로 병합. 08:40 제출 후 09:00 동시호가 체결 확인까지
    # overnight_morning_exit()가 블로킹되므로 09:11까지 하나의 연속된 창으로 처리한다.
    # ⭐ 2026-08-27: SPX 신호 갱신 시각이 08:30→07:00으로 당겨지면서 창 시작도 06:59로 함께 당김
    # (대시보드 하트비트가 07:00 신호조회 API 호출과 경합하지 않도록).
    ("06:59", "09:11"),   # 07:00 신호 갱신 + 08:40 매도+매수 동시 제출 + 09:00 동시호가 체결 확인
]


def _in_dashboard_skip_window(now_str: str) -> bool:
    for start, end in DASHBOARD_SKIP_WINDOWS:
        if start <= now_str <= end:
            return True
    return False


_dashboard_first_update_logged = False  # ⭐ 2026-08-13 신규: 최초 성공 시 1회만 INFO로 명시 확인


def update_dashboard(kis, system_status: str, mode: str, balance=None):
    """
    대시보드로 현재 계좌 상태 전송.
    balance를 인자로 넘기면(호출부에서 이미 조회한 값 재사용) 추가 API 호출 없이 전송만 한다.
    넘기지 않으면 캐시된 잔고(get_balance_cached)를 사용해 불필요한 실전 API 호출을 줄인다.
    """
    global _dashboard_first_update_logged
    try:
        query_time = datetime.now(KST).strftime("%H:%M:%S")  # 조회 시각 (잔고/보유 조회 시작 시점)
        if balance is None:
            balance = get_balance_cached(kis)

        # BalanceResult 객체에서 정보 추출
        cash = 0
        total_eval = 0
        total_loan = 0
        # ⭐ 수정(신규): 수량뿐 아니라 매입단가/현재가/평가손익/수익률까지 포함한
        # 상세 구조로 확장 - 증권사 앱의 "보유잔고" 표와 동일한 정보를 대시보드에서도
        # 보여주기 위함(자세한 배경은 StockItem 정의부 주석 참조).
        inv_detail = {"qty": 0, "avg_price": 0, "current_price": 0, "eval_pnl": 0, "eval_pnl_rate": 0.0, "day_open_price": 0}
        k200_detail = {"qty": 0, "avg_price": 0, "current_price": 0, "eval_pnl": 0, "eval_pnl_rate": 0.0, "day_open_price": 0}

        if balance:
            cash = int(float(balance.withdrawable)) if hasattr(balance, 'withdrawable') else 0
            total_eval = int(float(balance.total_eval)) if hasattr(balance, 'total_eval') else 0
            # ⭐ 2026-08-24 신규: 신용융자금(총대출잔액) - total_eval(순자산)이 이미
            # 이 금액을 차감한 값이므로 계산엔 안 쓰지만, 대시보드에 "이만큼은 빌린
            # 돈"이라고 보여주면 오늘 같은 괴리(순자산 vs 총평가금액 혼동)를 바로
            # 알아챌 수 있다.
            total_loan = int(float(balance.total_loan)) if hasattr(balance, 'total_loan') else 0
            inv_holding = next((s for s in balance.stocks if s.symbol == INVERSE_SYMBOL), None)
            k200_holding = next((s for s in balance.stocks if s.symbol == KOSPI200_SYMBOL), None)
            if inv_holding:
                inv_detail = {
                    "qty": int(inv_holding.qty),
                    "avg_price": inv_holding.avg_price,
                    "current_price": inv_holding.current_price,
                    "eval_pnl": inv_holding.eval_pnl,
                    "eval_pnl_rate": inv_holding.eval_pnl_rate,
                    "day_open_price": 0,   # 아래에서 채움(잔고조회 응답엔 시가가 없음)
                }
            if k200_holding:
                k200_detail = {
                    "qty": int(k200_holding.qty),
                    "avg_price": k200_holding.avg_price,
                    "current_price": k200_holding.current_price,
                    "eval_pnl": k200_holding.eval_pnl,
                    "eval_pnl_rate": k200_holding.eval_pnl_rate,
                    "day_open_price": 0,   # 아래에서 채움(잔고조회 응답엔 시가가 없음)
                }
        inv_qty = inv_detail["qty"]
        k200_qty = k200_detail["qty"]

        # ⭐ 2026-08-24 신규: "종가매수 손익 -2.5%이하" 경고 박스가 매입단가 대비가
        # 아니라 "당일 시가 대비 현재가" 기준으로 바뀌었으므로, 보유 중인 종목의
        # 오늘 시가(stck_oprc)를 별도로 한 번 더 조회한다(잔고조회 응답엔 시가
        # 필드가 없음 - notify_trade용 day_open_price와 같은 방식, _resolve_actual_
        # fill_price() 참조). 보유 종목이 없으면 조회하지 않는다(API 호출 절약).
        held_symbol = INVERSE_SYMBOL if inv_qty > 0 else (KOSPI200_SYMBOL if k200_qty > 0 else None)
        if held_symbol:
            try:
                price_data = _get_price_quick(kis, held_symbol)
                out = price_data.get("output", {}) or {}
                day_open = float(out.get("stck_oprc", 0)) or 0
                if inv_qty > 0:
                    inv_detail["day_open_price"] = day_open
                elif k200_qty > 0:
                    k200_detail["day_open_price"] = day_open
            except Exception as e:
                logger.warning(f"오늘 시가 조회 실패(손절 경고박스 계산용, 무시하고 진행): {e}")

        # 총 잔고 = 평가금액 (현금 + 주식평가액)
        total_balance = total_eval

        # 원금 대비 손익 / 수익률 (⭐ 원금은 대시보드가 단일 진실 소스 - 매번 조회)
        principal = get_principal()
        pnl = total_balance - principal
        return_pct = (pnl / principal * 100.0) if principal else 0.0

        # Buy&Hold 비교용 KOSPI200 ETF 현재가 (조회 실패해도 대시보드 갱신 자체는 계속되도록 try 분리)
        # ⭐ 수정: get_current_price()는 KIS API 응답 dict를 반환하는데, 기존 코드는 이 dict를
        # 그대로 payload["kospi200_price"]에 담아 보냈다. 대시보드 서버 record_daily_return()이
        # 이 값을 숫자로 취급해 buyhold 계산(dict/dict)을 시도하면 TypeError가 발생하고,
        # try/except에 묻혀 조용히 실패 → buy&hold 차트가 서비스 시작부터 전혀 작동하지
        # 않는 상태였다. 숫자값(stck_prpr)을 추출한 뒤 전달하도록 수정한다.
        kospi200_price = None
        try:
            price_data = _get_price_quick(kis, KOSPI200_SYMBOL)
            _p = float(price_data.get("output", {}).get("stck_prpr", 0))
            kospi200_price = _p if _p > 0 else None
        except Exception as e:
            logger.debug(f"KOSPI200 현재가 조회 실패 (무시, buyhold 비교 생략): {e}")

        # ⭐ 2026-08-14 신규: 대시보드 맨 아래 "100만원 매수가능수량" 계산기용.
        # position.inverse.current_price(위 inv_detail)는 KIS 잔고조회 응답에서만
        # 나오는 값이라, 오늘 인버스를 보유하고 있지 않으면(=매일 둘 중 하나만
        # 보유하는 이 전략상 흔한 상황) 0으로 비어있어 계산에 못 쓴다. 바로 위
        # kospi200_price와 동일하게, 보유 여부와 무관한 별도 현재가 조회를 추가한다.
        inverse_price = None
        try:
            price_data = _get_price_quick(kis, INVERSE_SYMBOL)
            _p = float(price_data.get("output", {}).get("stck_prpr", 0))
            inverse_price = _p if _p > 0 else None
        except Exception as e:
            logger.debug(f"인버스 현재가 조회 실패 (무시, 매수가능수량 계산기에 표시 안 됨): {e}")

        # 베이시스 신호 상태 (HALF_COND 모드용)
        basis_state = (basis_signal.load_signal_state() if basis_signal is not None else None) or {}
        # ⭐ 2026-08-01 수정: 필드명을 대시보드 dashboard_state["basis"] 기본 스키마
        # (spx_chg1d_percentile/spx_enough_history/spx_history_days, spx_close 포함)에
        # 맞췄다. update_state()가 "basis" 키를 통째로 교체(딥머지 아님)하는 구조라
        # 이름이 어긋나면 POST 직후부터 다음 /api/status GET이 basis_signal_state.json을
        # 다시 읽어 자가치유할 때까지 잠깐 스키마가 깨진 상태로 남는다. 또한 기존 코드는
        # "percentile"/"enough_history"/"history_days"에 구버전 basis_pct 윈도우 값
        # (basis_percentile/enough_history/history_days)을 넣고 있었는데, 이는 더 이상
        # 게이트에 안 쓰이는 레거시 값이라 - 대시보드 스키마가 실제로 뜻하는 SPX 기준
        # 값(spx_chg1d_percentile/spx_enough_history/spx_history_days)으로 바로잡았다.
        # 오버나이트 폐지 후 상태파일이 갱신되지 않으므로 오늘 날짜가 아니면 게이트를 켜진 것으로 표시하지 않는다
        _bs_fresh = basis_state.get("date") == datetime.now(KST).strftime("%Y-%m-%d")
        basis_info = {
            "gate_on": basis_state.get("overnight_gate", False) if _bs_fresh else False,
            "day_inverse_entry": basis_state.get("day_inverse_entry", False) if _bs_fresh else False,
            "spx_close": basis_state.get("spx_close", None),
            "spx_chg1d": basis_state.get("spx_chg1d", None),
            "spx_chg1d_percentile": basis_state.get("spx_chg1d_percentile", None),
            "date": basis_state.get("date", None),
            "spx_enough_history": basis_state.get("spx_enough_history", False),
            "spx_history_days": basis_state.get("spx_history_days", 0),
            "basis_pct": basis_state.get("basis_pct", None),
        }

        # ⭐ 2026-09-19 신규: 대시보드에 코스피 개인매매동향 증가/감소 표시를
        # 추가하기 위해 intraday_trend_state.json(intraday_trend_check_and_trade()가
        # 매 체크마다 기록)을 그대로 읽어 보낸다 - API 호출 없이 로컬 파일만 읽으므로
        # 이 하트비트 빈도로 불러도 부담 없다.
        # ⭐ 2026-09-21: 개인/외국인/기관 세 주체를 strategies 아래에 담아 보낸다.
        intraday_state = _load_intraday_state()
        # ⭐ 2026-09-22 신규: 매매 방식이 individual이어도 대시보드에서 "지금 다수결로
        # 하면 어느 방향이 될지" 미리 볼 수 있도록, 최신 개인/외국인/기관 direction만으로
        # 계산한 다수결 신호(매매와 무관, 표시 전용)를 함께 보낸다.
        consensus_preview_ups = sum(
            1 for k in VOTER_KEYS if intraday_state["strategies"][k].get("direction") == "up")
        consensus_preview_downs = sum(
            1 for k in VOTER_KEYS if intraday_state["strategies"][k].get("direction") == "down")
        if consensus_preview_ups >= CONSENSUS_MIN_AGREE:
            consensus_preview_direction = "up"
        elif consensus_preview_downs >= CONSENSUS_MIN_AGREE:
            consensus_preview_direction = "down"
        else:
            consensus_preview_direction = None
        # ⭐ 2026-09-23 신규: 지수 vs 개인/외국인/기관 "방향 일치율"(유사율) - 매매간격과
        # 무관하게 항상 1분 고정 간격으로 쌓인 전용 표본 이력(intraday_similarity_history_YYYY-MM-DD.json,
        # API 호출 없이 로컬 파일만 읽음)으로 계산한다. 대시보드에서 고른 측정 기간(전체 또는
        # 지정 구간)에 맞는 표본만 걸러서 쓴다.
        similarity_pct = _latest_similarity_pct()
        # ⭐ 2026-09-23 신규: 위 유사율 계산에 실제로 쓰인 표본 중 가장 최근 것의 수집 시각.
        # 세 주체 모두 같은 표본 집합(기간설정 공통 적용)을 쓰므로 값은 하나면 충분하지만,
        # 대시보드 쪽 구조(주체별 strategies 딕셔너리)에 맞춰 각 주체 항목에 동일하게 실어보낸다.
        similarity_sample_time = _latest_similarity_sample_time()
        # ⭐ 2026-09-23 신규: 기간2(화면 비교/모니터링 전용) - 실제 매매 기준(위 similarity_pct)과는
        # 완전히 별개이며, 대시보드에서 꺼져 있으면(enabled=False) 항상 None으로 온다.
        similarity_pct2 = _latest_similarity_pct2()
        similarity_sample_time2 = _latest_similarity_sample_time2()
        # ⭐ 표시용: 일시적 None이면 마지막 정상값을 다음 갱신 때까지 유지
        similarity_pct, similarity_sample_time, similarity_pct2, similarity_sample_time2 = \
            _hold_similarity_for_display(similarity_pct, similarity_sample_time,
                                         similarity_pct2, similarity_sample_time2)

        investor_trend_info = {
            "date": intraday_state.get("date"),
            "strategies": {
                k: {
                    "prev_value": intraday_state["strategies"][k].get("prev_value"),
                    "current_value": intraday_state["strategies"][k].get("last_value"),
                    "direction": intraday_state["strategies"][k].get("direction"),
                    "last_checked_slot": intraday_state["strategies"][k].get("last_checked_slot"),
                    "similarity_pct": similarity_pct.get(k),
                    "similarity_sample_time": similarity_sample_time,
                    "similarity_pct2": similarity_pct2.get(k),
                    "similarity_sample_time2": similarity_sample_time2,
                } for k in STRATEGY_KEYS
            },
            "consensus_direction": consensus_preview_direction,
        }

        payload = {
            "system_status": system_status,
            "mode": mode,
            "query_time": query_time,
            "balance": {
                "total": total_balance,
                "cash": cash,
                "eval": total_eval,
                "loan": total_loan,
                "principal": principal
            },
            "position": {
                "inverse": inv_detail,
                "kospi200": k200_detail
            },
            "pnl": pnl,
            "return_pct": return_pct,
            "kospi200_price": kospi200_price,
            "inverse_price": inverse_price,
            "basis": basis_info,
            "investor_trend": investor_trend_info
        }

        # ⭐ 2026-08-13: 기존엔 raise_for_status()를 안 불러서 401/404 같은 HTTP
        # 에러 응답도 "성공"처럼 조용히 지나갔고, 예외가 나더라도 logger.debug라
        # 기본 로그 레벨(INFO)에서는 절대 안 보였다. 대시보드가 "초기화 중"에서
        # 몇 분씩 안 풀리는데 터미널엔 에러가 전혀 안 뜨는 문제의 원인 - 이제
        # 상태코드를 확인하고, 실패 시 warning으로 남겨 원인(연결거부/타임아웃/
        # 인증토큰 불일치 등)이 터미널에 바로 보이게 한다.
        resp = requests.post(DASHBOARD_URL, json=payload, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        if not _dashboard_first_update_logged:
            logger.info("✅ 대시보드 연결 확인됨 (첫 업데이트 전송 성공)")
            _dashboard_first_update_logged = True
        logger.debug(f"대시보드 업데이트: {system_status} / 잔고:{total_balance}, 인버스:{inv_qty}, KOSPI200:{k200_qty}, 베이시스_게이트:{basis_info['gate_on']}")
        _push_intraday_history()  # ⭐ 2026-09-21: 대시보드 서버가 재시작돼도 그래프 이력이 복구되도록
        # ⭐ 2026-09-21: 투자주체별 수익현황(평가손익은 방금 조회한 현재가 기준)도 함께 갱신
        if kospi200_price:
            _last_prices["kospi200"] = kospi200_price
        if inverse_price:
            _last_prices["inverse"] = inverse_price
        _push_strategy_summary()
    except Exception as e:
        logger.warning(f"⚠️ 대시보드 업데이트 실패: {e}")


TRADE_URL = DASHBOARD_BASE_URL + "/api/trade"
ALERT_URL = DASHBOARD_BASE_URL + "/api/alert"
TRADE_UPDATE_URL = DASHBOARD_BASE_URL + "/api/trade/update"  # ⭐ 2026-08-03: 체결가 보정용 신규 엔드포인트


def notify_trade(symbol: str, side: str, qty: int, price=None, order_type: str = "", odno=None,
                  day_open_price=None):
    """
    주문 접수 건을 대시보드로 전송 (실시간 체결현황 카드에 표시).
    실패해도 매매 로직에는 영향 없음.

    ⭐ 2026-08-06 신규 인자 day_open_price: 당일 실제 시가(KIS 현재가 조회 응답의
    stck_oprc). 기존엔 이 함수의 price(체결가 추정값)를 "시가" 행에도 그대로
    재사용했는데, 매수 쪽은 09:00 정각 동시호가가 아니라 그 몇 초~몇십 초 뒤
    연속거래로 체결되어 실제 당일 시가와 몇 원~몇십 원 차이가 날 수 있다(실사용
    중 실제로 확인된 사례: 시가 1,095원 vs 체결가 1,099원). "시가"라는 라벨이
    붙은 이상 실제 거래소 시가를 보여줘야 하므로 별도 필드로 분리해서 보낸다.
    매도 쪽은 08:40에 미리 제출해 09:00 동시호가 매칭에 실제로 참여하므로 이
    둘이 사실상 같은 값이 되는 게 보통이지만, 매도도 동일하게 실측값을 보낸다.
    """
    try:
        payload = {
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "price": price,
            "day_open_price": day_open_price,
            "order_type": order_type,
            "odno": odno,
            "dry_run": DRY_RUN,
        }
        resp = requests.post(TRADE_URL, json=payload, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
    except Exception as e:
        logger.warning(f"⚠️ 체결현황 전송 실패: {e}")


def notify_trade_price_update(odno, price, day_open_price=None):
    """
    ⭐ 2026-08-03 신규: 체결 확인 후 실제(추정) 체결가로 대시보드에 이미 기록된
    체결 카드의 가격을 보정한다. 기존 notify_trade()는 주문 "제출 시점" 스냅샷
    가격만 보냈는데(그래서 "시가"가 실제 체결가와 5원 등 소액 차이가 났다),
    이 함수는 같은 odno의 기존 카드를 새로 추가하지 않고 그 자리에서 가격만
    갱신한다(같은 거래가 두 번 표시되는 걸 막기 위함 - simple_dashboard_server_v2.py
    의 update_trade_price() 참조). odno가 없으면(DRY_RUN 등) 스킵.
    실패해도 매매 로직에는 영향 없음.

    ⭐ 2026-08-06 신규 인자 day_open_price: _resolve_actual_fill_price()가 체결
    확인 "후"(=시장이 확실히 열려있는 시점) 재조회한 당일 실제 시가. sell_all()의
    사전 스냅샷(08:40, 개장 전이라 부정확할 수 있음)을 이걸로 덮어써서 보정한다.
    """
    if not odno:
        return
    try:
        payload = {"odno": odno, "price": price}
        if day_open_price:
            payload["day_open_price"] = day_open_price
        resp = requests.post(TRADE_UPDATE_URL, json=payload,
                             headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
    except Exception as e:
        logger.warning(f"⚠️ 체결가 보정 전송 실패: {e}")


_alert_throttle = {}       # message -> 마지막 카카오 전송 시각(time.time()) - 수정 #6용
ALERT_THROTTLE_SEC = 300   # 동일 메시지는 이 시간(초) 내에는 카카오로 재전송하지 않음


def notify_alert(level: str, message: str):
    """
    매매 실패/경고 등을 대시보드 로그에 즉시 노출 (실패해도 매매 로직에는 영향 없음).
    ⭐ level="error"인 알림은 카카오톡("나에게 보내기")으로도 즉시 전송한다.
    폰을 안 보고 있어도 놓치지 않도록 하기 위함 - 잔여 포지션 방치, 주문 실패 등
    수동 확인이 시급한 경우가 여기 해당한다. warning 이하는 대시보드에만 남긴다
    (전부 카카오로 보내면 서버 500 재시도 등 흔한 잡음까지 스팸처럼 쏟아짐).

    ⭐ 수정 #6(심각도 중간): 08:40-08:55/09:00-09:10 재시도 창에서 같은 매도/매수가
    계속 실패하면(예: 체결 미확인) 루프가 돌 때마다 overnight_morning_exit/entry가
    다시 호출되어 매번 동일한 error 알림이 나갔다 - 15분 창 동안 카카오 알림이
    최대 10여 통까지 반복 도착할 수 있었다. 동일한 message 문자열은
    ALERT_THROTTLE_SEC(기본 5분) 내에는 카카오 전송을 생략한다. 대시보드 쪽
    (requests.post)은 스로틀링하지 않고 매번 그대로 남겨서, 화면을 보면 실패가
    계속되고 있다는 건 알 수 있게 하고 "폰이 계속 울리는" 부분만 줄인다.
    """
    try:
        resp = requests.post(ALERT_URL, json={"level": level, "message": message},
                              headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
    except Exception as e:
        logger.warning(f"⚠️ 알림 전송 실패: {e}")

    if level == "error":
        now = time.time()
        last_sent = _alert_throttle.get(message, 0)
        if now - last_sent < ALERT_THROTTLE_SEC:
            logger.debug(f"카카오 알림 스로틀링(최근 {ALERT_THROTTLE_SEC:.0f}초 내 동일 메시지) - 생략: {message}")
            return
        _alert_throttle[message] = now
        if len(_alert_throttle) > 200:  # 장기 연속 가동 시 무한정 커지지 않도록 정리
            cutoff = now - ALERT_THROTTLE_SEC
            for k in [k for k, ts in _alert_throttle.items() if ts < cutoff]:
                del _alert_throttle[k]
        try:
            from kakao_alert import send_kakao_message
            send_kakao_message(f"[매매알림] {message}")
        except Exception as e:
            logger.debug(f"카카오 알림 전송 실패 (무시): {e}")

# ============================================================
# 설정
# ============================================================
# ⚠️⚠️ 2026-08-01: 이번 수정에서 게이트 계산 순서(update_after_close),
# 08:40/09:00 실행 함수의 반환값 처리(overnight_morning_exit/entry), 매수
# 수량 산정 로직(buy_all_available_market)까지 핵심 매매 경로를 여러 곳 고쳤다.
# 원칙대로면 모의투자로 먼저 검증했어야 하지만, secret_virtual.json에 유효한
# 모의투자 키가 없어 토큰 발급이 403으로 막혀 검증이 불가능한 상태였다(모의/실전
# 키는 KIS에서 서로 다른 별개 키). 사용자 확인 후 실전 키로 되돌렸다 - 첫 1~2
# 거래일은 로그를 특히 주의 깊게 볼 것을 권장.
USE_VIRTUAL = False          # ⚠️ True=모의투자(안전), False=실전투자(진짜 돈)
INVEST_MODE = "OVERNIGHT_ONLY"
# ⚠️ 2026-07: 신호(SPX chg1d 부호) 기반 방향 판단은 그대로 유지. 매매 타이밍은 08:40
#   시가매도 → 09:00:05 시가매수(overnight_morning_exit/overnight_morning_entry 참고)로
#   통일했다. chg1d>=+0.15%이면 KOSPI200, chg1d<=-0.15%이면 인버스가 그날의 매수
#   대상이다(⭐ 2026-08-23: ±0.15% 미만이면 매매금지·현금 보유 - basis_signal.py의
#   SPX_CHG1D_TRADE_MIN 참조).

INVERSE_SYMBOL = "114800"   # KODEX 200선물인버스 (실제 쓰는 종목코드로 교체)
KOSPI200_SYMBOL = "069500"  # KODEX 200

# ⭐⭐ 2026-08-14 5차 수정: 매매 고정수량(5주/500주)을 대시보드에서 설정할 수 있게
# 바꿨다. 이 dict는 이제 "기본값이자 최후 폴백"일 뿐이고, 실제 매수 시 쓰이는 값은
# 아래 get_trade_qty()가 대시보드(GET /api/trade_qty, source of truth는
# simple_dashboard_server_v2.py의 trade_qty.json)에서 읽어온다 - get_principal()과
# 완전히 동일한 패턴이다: 대시보드가 죽어있으면 ①메모리 캐시 → ②로컬 파일 캐시 →
# ③이 폴백값 순으로 대체된다. 매도에는 안 쓰인다(매도는 항상 실제 보유수량
# 전량을 팔므로 "목표 수량" 개념이 필요 없음 - overnight_morning_exit() [1]단계 참조).
# ⚠️ 두 종목의 1주당 가격 차이를 감안해, 평소엔 대시보드에서 값을 설정할 것 -
# 이 값은 대시보드에 한 번도 접속 못 한 최초 실행 등 정말 최후의 순간에만 쓰인다.
# ⭐ 2026-09-17 수정: 이 dict는 원래 폐지된 오버나잇 전략(08:40/09:00 동시호가
# 교체매매)이 쓰던 폴백값(5주/500주)이었다. 이제 개인매매동향 장중 전략
# (intraday_trend_check_and_trade)이 이 dict(및 get_trade_qty())를 직접 쓰도록
# 바뀌면서, 그 전략이 그동안 하드코딩해 쓰던 값(아래 INTRADAY_KOSPI200_BUY_QTY=1,
# INTRADAY_INVERSE_BUY_QTY=100)으로 맞춰 갱신한다 - 대시보드에 한 번도 접속하지
# 못한 상태에서 이 폴백이 실제로 쓰이면, 기존 장중 전략과 동일한 수량으로
# 동작해야 하기 때문이다. ⚠️ 대시보드의 trade_qty.json에 예전 오버나이트 값
# (5/500)이 이미 저장돼 있다면 이 폴백이 아니라 그 저장값이 우선 적용되니,
# 처음 실행 시 대시보드에서 매매수량을 원하는 값으로 확인/재설정할 것.
TRADE_QTY_FALLBACK = {
    KOSPI200_SYMBOL: 1,    # KODEX200 (대시보드 미연결 시 최후 폴백값)
    INVERSE_SYMBOL: 100,   # KODEX200선물인버스 (대시보드 미연결 시 최후 폴백값)
}

# ⭐ 2026-10-31: 가상(측정만) 전략은 대시보드 "매매 고정수량"과 무관하게 항상 이 측정용 고정수량으로 계산·기록한다.
#   (이유: 실주문 수량을 바꾸면 날짜마다 가상 손익의 단위가 달라져 전략 비교·합계가 틀어진다 - 10/26 8주, 10/27 30주, 10/28 3주 사례)
#   실주문(매매 적용) 전략은 지금처럼 대시보드 고정수량 + 매수가능수량 클램프를 그대로 따른다.
#   backfill.py 의 기본 수량(TRADE_QTY_FALLBACK)과 같은 1주/100주라, 과거 백필 기록과 새 가상 기록의 단위가 일치한다.
#   되돌리려면 VIRTUAL_FIXED_QTY_ENABLED = False.
VIRTUAL_FIXED_QTY_ENABLED = True
VIRTUAL_TRADE_QTY = {
    KOSPI200_SYMBOL: 3,     # KODEX200 (가상 측정용 폴백 - 금액 방식이 켜져 있으면 기준가를 모를 때만 사용)
    INVERSE_SYMBOL: 300,    # KODEX200선물인버스 (가상 측정용 폴백)
}

# ⭐ 2026-11-01: 가상(측정만) 수량 = KODEX200 은 VIRTUAL_TRADE_QTY 고정수량(3주), 인버스는 그 3주 매수금액에 맞춰 매일 조정한다.
#   인버스 수량 = 반올림(KODEX200 수량 x KODEX200 기준가 / 인버스 기준가), 최소 1주. 두 ETF 가 서로 반대로 움직여도 매수 금액 비율이 거의 1:1로 유지된다.
#   기준가는 그날 처음 잡힌 가격으로 하루 동안 고정한다(그날 통계 단위가 모든 전략에서 같다). 재시작해도 파일에 저장된 같은 값을 쓴다.
#   기준가를 아직 모르면 VIRTUAL_TRADE_QTY 의 인버스 고정수량(300주)으로 대신한다. 끄려면 VIRTUAL_AMOUNT_QTY_ENABLED = False(인버스도 고정수량).
#   backfill.py 의 기본 규칙(KODEX200 3주 고정 + 인버스 금액 맞춤)과 같다.
VIRTUAL_AMOUNT_QTY_ENABLED = True
VIRTUAL_REF_PX_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "virtual_ref_px.json")
_virtual_ref_px = {"date": None, "kospi200": None, "inverse": None}


def _amount_to_qty(amount: float, price: float) -> int:
    """금액/가격을 반올림(0.5 는 올림)한 수량. 1주 미만이면 1주."""
    if not price or price <= 0:
        return 0
    return max(1, int(float(amount) / float(price) + 0.5 + 1e-9))


# 실매매·가상매매 공통 투자금(전략 1개의 1회 진입 금액, 원). 0 이면 종전 고정수량 방식.
INVEST_KRW = 1_000_000
MAX_ENTRY_MULT = 2        # 배수 전략도 전략 1개의 보유 원가는 INVEST_KRW x 이 값까지


def _invest_qty(symbol: str) -> int:
    """INVEST_KRW 를 넘지 않는 수량(내림). 가격은 하루 동안 고정한 기준가, 없으면 최근 1분 표본. 가격을 모르면 0."""
    field, sample = ("kospi200", "k200") if symbol == KOSPI200_SYMBOL else ("inverse", "inv")
    px = _virtual_ref_prices().get(field)
    if not px:
        try:
            pts = _load_similarity_history(datetime.now(KST).date().isoformat()).get("points") or []
            px = next((float(p[sample]) for p in reversed(pts) if p.get(sample)), None)
        except Exception as e:
            logger.warning(f"[투자금] 가격 조회 실패: {e}")
    return int(INVEST_KRW // float(px)) if px and float(px) > 0 else 0


def _virtual_ref_prices() -> dict:
    """오늘의 기준가({"kospi200","inverse"}). 오늘 처음 가격이 잡힌 값을 하루 동안 고정하고, 재시작해도 같은 값을 쓰게 파일에 저장한다."""
    today = datetime.now(KST).date().isoformat()
    if _virtual_ref_px.get("date") != today:
        _virtual_ref_px.update({"date": today, "kospi200": None, "inverse": None})
        try:
            if os.path.exists(VIRTUAL_REF_PX_FILE):
                with open(VIRTUAL_REF_PX_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if raw.get("date") == today:
                    for k in ("kospi200", "inverse"):
                        v = raw.get(k)
                        _virtual_ref_px[k] = float(v) if v else None
        except Exception as e:
            logger.debug(f"가상 기준가 파일 로드 실패(무시): {e}")
    changed = False
    for k in ("kospi200", "inverse"):
        if not _virtual_ref_px.get(k):
            px = (globals().get("_last_prices") or {}).get(k)
            if px and float(px) > 0:
                _virtual_ref_px[k] = float(px)
                changed = True
    if changed:
        try:
            _atomic_write_json(VIRTUAL_REF_PX_FILE, dict(_virtual_ref_px), ensure_ascii=False)
        except Exception as e:
            logger.debug(f"가상 기준가 파일 저장 실패(무시): {e}")
    return _virtual_ref_px


def get_virtual_qty(symbol: str) -> int:
    """가상(측정만) 전략의 수량. KODEX200 은 고정수량, 인버스는 (고정수량 x KODEX200 기준가)에 맞춰 반올림(최소 1주). 기준가를 모르면 고정수량."""
    fixed = int(VIRTUAL_TRADE_QTY.get(symbol, TRADE_QTY_FALLBACK.get(symbol, 0)))
    if INVEST_KRW > 0:
        return _invest_qty(symbol)
    if not VIRTUAL_AMOUNT_QTY_ENABLED or symbol != INVERSE_SYMBOL:
        return fixed
    try:
        ref = _virtual_ref_prices()
        pk, pi = ref.get("kospi200"), ref.get("inverse")
        kq = int(VIRTUAL_TRADE_QTY.get(KOSPI200_SYMBOL, TRADE_QTY_FALLBACK.get(KOSPI200_SYMBOL, 0)))
        q = _amount_to_qty(kq * pk, pi) if (pk and pi and kq > 0) else 0
        return q if q > 0 else fixed
    except Exception as e:
        logger.debug(f"가상 인버스 수량 계산 실패 - 고정수량 사용: {e}")
        return fixed


DASHBOARD_TRADE_QTY_URL = DASHBOARD_BASE_URL + "/api/trade_qty"
TRADE_QTY_LOCAL_CACHE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "trade_qty_local_cache.json"
)
_trade_qty_cache = {"value": None, "per": {}, "ts": 0.0, "mode": "fixed"}  # value: {symbol: qty}(일괄값) / per: {전략키: {symbol: qty}}(개별값) 형태로 정규화해서 저장
TRADE_QTY_CACHE_TTL_SEC = 30  # get_principal()과 동일한 TTL - 매 호출마다 API 왕복 안 하도록


def _normalize_per_strategy_qty(raw) -> dict:
    """⭐ 2026-11-01: 대시보드 응답/로컬 캐시의 per_strategy({전략키: {kospi200_qty, inverse_qty}})를
    {전략키: {symbol: qty}}로 정규화한다. 양의 정수만 인정하고 잘못된 항목은 버린다(버려진 항목은 일괄값을 따른다)."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        if not isinstance(v, dict):
            continue
        ent = {}
        for fld, sym in (("kospi200_qty", KOSPI200_SYMBOL), ("inverse_qty", INVERSE_SYMBOL)):
            try:
                q = int(v.get(fld) or 0)
            except (TypeError, ValueError):
                q = 0
            if q > 0:
                ent[sym] = q
        if ent:
            out[str(k)] = ent
    return out


def _auto_inverse_qty(kospi_qty: int, fallback: int) -> int:
    """⭐ 자동 수량: 인버스 수량 = KODEX200 수량 x KODEX200 기준가 / 인버스 기준가 (반올림, 최소 1주).
    기준가는 하루 동안 고정(_virtual_ref_prices: 오늘 처음 잡힌 가격, 재시작해도 파일로 유지)이라 장중에 목표 수량이 흔들리지 않는다.
    가격을 모르거나 계산이 안 되면 fallback(고정 모드 인버스 수량)을 쓴다."""
    try:
        ref = _virtual_ref_prices()
        pk, pi = ref.get("kospi200"), ref.get("inverse")
        if pk and pi and kospi_qty and kospi_qty > 0:
            q = _amount_to_qty(kospi_qty * pk, pi)
            if q > 0:
                return int(q)
    except Exception as e:
        logger.debug(f"자동 인버스 수량 계산 실패 - 고정수량 사용: {e}")
    return int(fallback)


def _pick_trade_qty(symbol: str, key, glob: dict, per: dict) -> int:
    """전략 개별 수량(있으면) → 일괄 수량 → 최후 폴백 순으로 수량을 고른다.
    ⭐ 수량 방식 '자동'(대시보드 qty_mode=auto)이면 인버스 수량은 KODEX200 수량·가격에 맞춰 자동 계산한다
    (전략별 개별 인버스 수량을 직접 지정한 전략은 그 값을 그대로 쓴다)."""
    ent = (per or {}).get(key, {}) if key else {}
    if key:
        q = ent.get(symbol)
        if q and q > 0:
            return int(q)
    if symbol == INVERSE_SYMBOL and _trade_qty_cache.get("mode") == "auto":
        kq = ent.get(KOSPI200_SYMBOL) or glob.get(KOSPI200_SYMBOL, TRADE_QTY_FALLBACK.get(KOSPI200_SYMBOL, 0))
        return _auto_inverse_qty(int(kq or 0), glob.get(symbol, TRADE_QTY_FALLBACK.get(symbol, 0)))
    return glob.get(symbol, TRADE_QTY_FALLBACK.get(symbol, 0))


def _read_trade_qty_local_file():
    try:
        if os.path.exists(TRADE_QTY_LOCAL_CACHE_FILE):
            with open(TRADE_QTY_LOCAL_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.debug(f"매매수량 로컬 캐시 파일 로드 실패 (무시): {e}")
    return None


def _load_trade_qty_local_cache() -> dict:
    """재시작 직후(메모리 캐시가 비어있을 때) 쓰는 로컬 파일 폴백(일괄값). 실패 시 None."""
    raw = _read_trade_qty_local_file()
    if isinstance(raw, dict):
        try:
            result = {
                KOSPI200_SYMBOL: int(raw.get("kospi200_qty", 0)),
                INVERSE_SYMBOL: int(raw.get("inverse_qty", 0)),
            }
            if result[KOSPI200_SYMBOL] > 0 and result[INVERSE_SYMBOL] > 0:
                return result
        except Exception as e:
            logger.debug(f"매매수량 로컬 캐시 파일 해석 실패 (무시): {e}")
    return None


def _load_trade_qty_local_per() -> dict:
    """로컬 파일 폴백의 전략별 개별 수량({전략키: {symbol: qty}}). 없으면 빈 dict."""
    raw = _read_trade_qty_local_file()
    return _normalize_per_strategy_qty(raw.get("per_strategy")) if isinstance(raw, dict) else {}


def _load_trade_qty_local_mode() -> str:
    raw = _read_trade_qty_local_file()
    return "auto" if (isinstance(raw, dict) and raw.get("qty_mode") == "auto") else "fixed"


def _save_trade_qty_local_cache(qty_by_symbol: dict, per: Optional[dict] = None) -> None:
    try:
        payload = {
            "qty_mode": _trade_qty_cache.get("mode") or "fixed",
            "kospi200_qty": qty_by_symbol.get(KOSPI200_SYMBOL),
            "inverse_qty": qty_by_symbol.get(INVERSE_SYMBOL),
            "per_strategy": {
                k: {"kospi200_qty": v.get(KOSPI200_SYMBOL), "inverse_qty": v.get(INVERSE_SYMBOL)}
                for k, v in (per or {}).items()
            },
        }
        _atomic_write_json(TRADE_QTY_LOCAL_CACHE_FILE, payload, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"매매수량 로컬 캐시 파일 저장 실패 (무시): {e}")


def get_trade_qty(symbol: str, force: bool = False, key: Optional[str] = None) -> int:
    """
    대시보드에 저장된 매매 고정수량(KOSPI200/인버스)을 조회해 symbol에 해당하는
    수량을 반환한다. get_principal()과 동일한 폴백 구조:
      ①TTL(TRADE_QTY_CACHE_TTL_SEC) 이내면 캐싱된 값 재사용
      → (새로 조회 실패 시) ②마지막으로 성공했던 메모리 캐시
      → ③로컬 파일 캐시(재시작으로 ②가 비어있는 경우 대비)
      → ④TRADE_QTY_FALLBACK(하드코딩된 최후 폴백)
    조회 실패로 매수 자체가 죽는 일은 없어야 하므로 예외를 던지지 않는다.
    ⭐ 2026-10-31: 가상(측정만) 전략 실행 중(_virt_on())에는 대시보드 값을 읽지 않고 get_virtual_qty()(KODEX200 3주 고정, 인버스는 같은 금액에 맞춰 조정)를 돌려준다.
    ⭐ 2026-11-01: key(전략 원장키)를 주면 대시보드의 "전략별 개별 수량"(per_strategy)이 있을 때 그 값을, 없으면 "일괄 수량"을 돌려준다.
      개별값은 종목별로 따로 지정할 수 있고(예: 인버스만 개별), 지정하지 않은 종목은 일괄값을 따른다. key=None이면 항상 일괄값.
    """
    if VIRTUAL_FIXED_QTY_ENABLED and _virt_on():
        return get_virtual_qty(symbol)
    if INVEST_KRW > 0:                       # 대시보드 고정수량 대신 금액 기준
        return _invest_qty(symbol)
    now = time.time()
    if not force and _trade_qty_cache["value"] is not None \
            and (now - _trade_qty_cache["ts"]) < TRADE_QTY_CACHE_TTL_SEC:
        return _pick_trade_qty(symbol, key, _trade_qty_cache["value"], _trade_qty_cache.get("per"))

    if not force and _dashboard_recently_failed("trade_qty"):
        if _trade_qty_cache["value"] is not None:
            return _pick_trade_qty(symbol, key, _trade_qty_cache["value"], _trade_qty_cache.get("per"))
        _lq = _load_trade_qty_local_cache()
        if _lq is not None:
            _trade_qty_cache["mode"] = _load_trade_qty_local_mode()
            return _pick_trade_qty(symbol, key, _lq, _load_trade_qty_local_per())
        return TRADE_QTY_FALLBACK.get(symbol, 0)

    try:
        resp = requests.get(DASHBOARD_TRADE_QTY_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
        resp.raise_for_status()
        raw = resp.json()
        qty_by_symbol = {
            KOSPI200_SYMBOL: int(raw.get("kospi200_qty", 0)),
            INVERSE_SYMBOL: int(raw.get("inverse_qty", 0)),
        }
        if qty_by_symbol[KOSPI200_SYMBOL] <= 0 or qty_by_symbol[INVERSE_SYMBOL] <= 0:
            raise ValueError(f"매매수량 값이 비정상({qty_by_symbol})")
        per = _normalize_per_strategy_qty(raw.get("per_strategy"))
        _trade_qty_cache["mode"] = "auto" if raw.get("qty_mode") == "auto" else "fixed"      # ⭐ 수량 방식(고정/자동)
        _trade_qty_cache["value"] = qty_by_symbol
        _trade_qty_cache["per"] = per
        _trade_qty_cache["ts"] = now
        _save_trade_qty_local_cache(qty_by_symbol, per)
        return _pick_trade_qty(symbol, key, qty_by_symbol, per)
    except Exception as e:
        _mark_dashboard_failed("trade_qty")
        if _trade_qty_cache["value"] is not None:
            logger.warning(f"매매수량 조회 실패 - 캐시된 값({_trade_qty_cache['value']}, 개별 {len(_trade_qty_cache.get('per') or {})}개 전략) 재사용: {e}")
            return _pick_trade_qty(symbol, key, _trade_qty_cache["value"], _trade_qty_cache.get("per"))
        local_cached = _load_trade_qty_local_cache()
        if local_cached is not None:
            local_per = _load_trade_qty_local_per()
            logger.warning(f"매매수량 조회 실패, 메모리 캐시도 없음 - 로컬 파일 캐시값({local_cached}, 개별 {len(local_per)}개 전략) 사용: {e}")
            _trade_qty_cache["value"] = local_cached
            _trade_qty_cache["per"] = local_per
            _trade_qty_cache["mode"] = _load_trade_qty_local_mode()
            _trade_qty_cache["ts"] = now
            return _pick_trade_qty(symbol, key, local_cached, local_per)
        logger.warning(f"매매수량 조회 실패, 캐시도 없음 - 기본값({TRADE_QTY_FALLBACK}) 사용: {e}")
        return TRADE_QTY_FALLBACK.get(symbol, 0)


FILL_CHECK_TIMEOUT_SEC = 180
FILL_CHECK_POLL_SEC = 5

# ⭐ 동시호가(단일가) 매도 → 매수 체이닝 버그 수정용 설정
# 기존 문제: 08:40에 매도주문 제출 직후 바로 wait_for_fill()을 180초만 폴링하고
# 끝났는데, 실제 체결은 09:00 동시호가 단일가에 이르러서야 일어난다(08:40~09:00
# 사이는 시간이 훨씬 더 걸림). 그 결과 wait_for_fill이 타임아웃(체결 미확인)으로
# 끝나버려서 뒤이은 매수(인버스/KOSPI200)가 스킵되는 경우가 발생했다.
# → 매도 주문 제출 후 "실제 동시호가 체결 시각"까지 먼저 대기했다가, 그 이후에만
#   (이미 체결이 끝났을 시점이므로) 짧게 체결 확인 폴링을 한다.
MARKET_OPEN_MATCH_TIME  = "09:00:00"  # 시가 동시호가 체결 시각 (특수일정일은 아래 SPECIAL_SCHEDULE_DAYS 우선)
MARKET_CLOSE_MATCH_TIME = "15:30:00"  # 종가 동시호가 체결 시각(현재 미사용, 참고용으로 유지)

# ⭐ 수정 #3(심각도 높음): 수능일처럼 "휴장은 아니지만 개장/폐장 시각이 통째로
# 순연되는 날"을 위한 예외 일정표. EXTRA_HOLIDAYS(휴장일)와는 완전히 별개다 -
# 이 날은 정상적으로 장이 열리므로 is_trading_day()에는 포함하면 안 되고, 대신
# MARKET_OPEN_MATCH_TIME을 그날 하루만 다른 값으로 바꿔줘야 한다.
# 반영 안 하면: 08:40에 매도 제출 → get_market_open_match_time()이 없던 시절엔
# 09:00을 그대로 기다렸다가 60초만 체결확인 폴링 → 실제 체결은 1시간 뒤(10:00)에
# 일어나므로 "체결 미확인"으로 오판 → 뒤이은 매수(09:00~09:10 창)도 스킵됨.
# 확인된 사실: 2027학년도 대학수학능력시험은 2026년 11월 19일(목) 시행 예정이며,
# 수능일은 수험생 이동 편의를 위해 개장·폐장이 각각 1시간씩 순연된다(통상 10:00
# 개장/16:30 폐장). 매년 8월 넷째 주쯤 교육부가 다음 해 수능일을 발표하니,
# EXTRA_HOLIDAYS를 연말에 갱신할 때 이 표도 같이 확인할 것.
SPECIAL_SCHEDULE_DAYS = {
    "2026-11-19": {"open": "10:00:00", "close": "16:30:00"},  # 2027학년도 수능 - 1시간 순연
    "2027-01-04": {"open": "10:00:00", "close": "15:30:00"},  # 새해 개장식 - 개장만 1시간 순연
    "2027-11-18": {"open": "10:00:00", "close": "16:30:00"},  # 2028학년도 수능 - 1시간 순연
}


def _open_shift_sec(day_str: str) -> int:
    """⭐ 개장 순연일(SPECIAL_SCHEDULE_DAYS, 예: 수능일)이면 평소 개장(09:00) 대비 순연된 초(예: 3600), 아니면 0.
    장중 전략 시작시각/유사도 표본 수집 시작/B8b·A10b 첫 평가를 이만큼 뒤로 민다(개장 전 주문 방지)."""
    special = SPECIAL_SCHEDULE_DAYS.get(day_str)
    if not special:
        return 0

    def _s(t: str) -> int:
        h, m, s = (int(x) for x in t.split(":"))
        return h * 3600 + m * 60 + s
    return max(0, _s(special["open"]) - _s(MARKET_OPEN_MATCH_TIME))


def _shift_hhmm(hhmm: str, shift_sec: int) -> str:
    """\"HH:MM\" 문자열을 shift_sec만큼 뒤로 민다(하루를 넘지 않게 23:59로 제한)."""
    if not shift_sec:
        return hhmm
    h, m = (int(x) for x in hhmm.split(":")[:2])
    t = max(0, min(h * 3600 + m * 60 + int(shift_sec), 23 * 3600 + 59 * 60))
    return f"{t // 3600:02d}:{(t % 3600) // 60:02d}"


EXTRA_HOLIDAYS = set([
    # ⭐ 2026-07-30: is_trading_day()이 요일(토/일)만 걸러내고 이 목록은 사실상 비어
    # 있었다(유일한 항목이 주석 처리) - 즉 대체공휴일/임시공휴일처럼 "평일인데 장이
    # 안 여는 날"을 하나도 못 걸렀다. 특히 8/17(월, 광복절 대체공휴일)이 3주도 안
    # 남은 상태였다. 아래는 우주항공청 '2026년 월력요항' 기준 KRX 2026년 휴장일 중
    # 평일에 해당하는 날짜만 모은 것(주말은 위 weekday()>=5 체크로 이미 걸러지므로
    # 제외). 서로 다른 출처 2곳(장애인인식개선신문, 위기브)으로 교차 확인함.
    # ⚠️ 정부가 추가로 임시공휴일을 지정하면(예: 선거일 등) 그때그때 갱신 필요 -
    # 특히 매년 12월경 다음해 KRX 휴장일 공지가 나오면 이 목록을 새로 확인할 것.
    "2026-01-01",  # 신정
    "2026-02-16",  # 설날 연휴
    "2026-02-17",  # 설날
    "2026-02-18",  # 설날 연휴
    "2026-03-02",  # 삼일절 대체공휴일 (3/1이 일요일)
    "2026-05-01",  # 근로자의 날 (증권시장 휴장)
    "2026-05-05",  # 어린이날
    "2026-05-25",  # 부처님오신날 대체공휴일 (5/24가 일요일)
    "2026-06-03",  # 전국동시지방선거 (임시공휴일)
    "2026-07-17",  # 제헌절 (2026년부터 법정공휴일 재지정, KRX 휴장 공지)
    "2026-08-17",  # 광복절 대체공휴일 (8/15가 토요일) - ⚠️ 이번 달 기준 최우선 확인 대상
    "2026-09-24",  # 추석 연휴
    "2026-09-25",  # 추석
    "2026-10-05",  # 개천절 대체공휴일 (10/3이 토요일)
    "2026-10-09",  # 한글날
    "2026-12-25",  # 성탄절
    "2026-12-31",  # KRX 연말 특별휴장 (2026년 마지막 거래일은 12/30)
    # ⭐ v5.23(2026-10-19): 2027년 평일 휴장일 - 우주항공청 '2027년 월력요항'(2026-06-29 발표) 기준.
    # ⚠️ KRX 2027년 휴장일 공지(통상 12월)가 나오면 반드시 대조할 것(특히 노동절 대체일 5/3, 제헌절 대체일 7/19).
    "2027-01-01",  # 신정
    "2027-02-08",  # 설날 연휴 (설날 2/7 일요일)
    "2027-02-09",  # 설날 대체공휴일
    "2027-03-01",  # 삼일절
    "2027-05-03",  # 노동절 대체공휴일 (5/1이 토요일)
    "2027-05-05",  # 어린이날
    "2027-05-13",  # 부처님오신날
    "2027-07-19",  # 제헌절 대체공휴일 (7/17이 토요일)
    "2027-08-16",  # 광복절 대체공휴일 (8/15가 일요일)
    "2027-09-14",  # 추석 연휴
    "2027-09-15",  # 추석
    "2027-09-16",  # 추석 연휴
    "2027-10-04",  # 개천절 대체공휴일 (10/3이 일요일)
    "2027-10-11",  # 한글날 대체공휴일 (10/9가 토요일)
    "2027-12-27",  # 성탄절 대체공휴일 (12/25가 토요일)
    "2027-12-31",  # KRX 연말 특별휴장(예상 - 12월 공지로 확인)
])

# ⚠️⚠️ 2026-08-01: 모의투자 키(secret_virtual.json) 403 문제로 사전 검증이
# 불가능해, 사용자 확인 후 USE_VIRTUAL과 함께 실거래로 되돌렸다. 특히
# overnight_morning_exit/entry의 반환값·재시도, update_after_close의 새 실행
# 순서, FIXED_BUY_AMOUNT 기반 수량 계산은 아직 실계좌로는 검증된 적이 없는
# 로직이니 처음 1~2 거래일은 로그(및 대시보드 체결현황)를 특히 주의 깊게 볼 것.
DRY_RUN = False   # ⚠️ 실매매 전환 - 실제 계좌로 주문이 나갑니다

# --- 개인매매동향 기반 장중 전략 (09:30~15:20, 대시보드 매매간격마다 체크) ---
# ⭐⭐ 2026-09-17 신규: 개인 순매수 수량(당일 누적) 증감을 신호로 인버스/KODEX200을
# 교체매매한다. 오버나잇(SPX게이트) 전략을 완전히 대체한다(사용자 확인 완료).
#   ⭐ 2026-09-22: 신호 기준을 순매수 "수량"에서 순매수 "금액(대금)"으로 변경(사용자 요청).
#   아래 문단들의 "수량"은 이 변경 이전 기록이므로 최신 필드/단위는 STRATEGIES와
#   kis_client_v2.py의 _MARKET_TREND_AMOUNT_FIELD_CANDIDATES를 기준으로 볼 것.
#   ⭐ 2026-09-21: 개인 외에 외국인/기관 순매수도 같은 방식으로 측정하고, 대시보드 "매매 적용"에서
#   선택한 주체만 각자 독립(자기 원장/자기 방향)으로 매매한다(get_strategy_settings()).
#   주체별 방향: 기본(follow)은 증가→KODEX200 / 감소→인버스, reverse는 그 반대. 종목별 매매
#   방식은 방향과 무관하게 종목에 붙어 있다(종전과 동일, 매도 대상만 자기 몫으로 한정):
#   - KODEX200 매수: 보유분(인버스+KODEX200) 전량매도 → KODEX200 get_trade_qty주 매수
#   - 인버스 매수:   KODEX200 보유분 전량매도 → 인버스 get_trade_qty주 추가매수
#                    (기존 인버스 보유분은 그대로 두고 추가매수 - 같은 신호가 반복되면 누적됨)
#   - 09:30 이전/15:20 이후에는 신규 신호 매매를 하지 않고, 15:25에 전량 시장가 매도
INTRADAY_TREND_MARKET_CODE = "0001"        # 개인 순매수 동향을 조회할 시장(코스피 지수 전체, 개별종목 아님). 코스피=0001/코스닥=1001/코스피200=2001
INTRADAY_START_TIME = "09:30"              # ⭐ 대시보드에서 바꾸면 get_intraday_start_time()이 그 값을 우선 사용 - 이 상수는 "기본값이자 최후 폴백"
INTRADAY_END_TIME = "15:20"                # 이 시각까지만 신규 신호 매매
# ⭐ 신규(패치): 신규 주문 차단 시각을 "초 단위"로 비교한다. INTRADAY_END_TIME 은 "HH:MM" 문자열 비교
# (`<= "15:20"`)라서 15:20:00~15:20:59 가 전부 통과했다. 15:20:00 부터는 종가 동시호가 구간이라 시장가
# 주문은 15:30 종가 단일가에서야 체결된다. 그러면 15:25 청산은 계좌에 보유가 없다고 보고 끝나
# (final_sell_done_date 기록), 15:30에 체결된 매수분이 그대로 오버나이트로 남는다.
NEW_ORDER_CUTOFF_HMS = INTRADAY_END_TIME + ":00"


def _past_new_order_cutoff(now=None) -> bool:
    """KST 기준 NEW_ORDER_CUTOFF_HMS(15:20:00) 이상이면 True - 신규 신호 매매/매수 금지."""
    now = now or datetime.now(KST)
    return now.strftime("%H:%M:%S") >= NEW_ORDER_CUTOFF_HMS
INTRADAY_FINAL_SELL_TIME = "15:25"         # 이 시각부터 전량 시장가 매도(당일 청산)

# ⭐ 2026-09-18: 신호 기준을 "KODEX200 종목 자체의 개인 순매수"(get_investor_trend,
# 종목별 TR)에서 "코스피 지수 전체의 개인 순매수"(get_investor_trend_market,
# 시장별 TR)로 변경. 사용자 의도가 애초에 개별종목이 아닌 코스피 전체 개인매매
# 동향이었다(kis_client_v2.py의 get_investor_trend_market() 참조).
# ⚠️ get_investor_trend_market()은 응답 필드명이 아직 실거래로 검증되지
# 않았다 - kis_client_v2.py 해당 함수 docstring 참조. 처음 실행 시 로그의
# raw 조회값을 한 번 확인할 것을 권장.

# ⭐ 2026-09-19: 목표 시각(INTRADAY_CHECK_TIMES) 폴링 삭제 → 대시보드 매매간격 폴링 복원.
# 체크/매매 주기는 대시보드의 매매간격(check_interval_sec)을 따른다.
INTRADAY_CHECK_INTERVAL_SEC = 300          # get_check_interval() 실패 시의 "최후 폴백" 기본값 - 실제 간격은 대시보드(check_interval_sec) 설정을 따른다
INTRADAY_CHECK_RETRY_SEC = 60              # 조회 실패 시 재시도 최소 대기(초) - 실패가 계속돼도 20초마다 API를 두드리지 않도록
INTRADAY_INVERSE_BUY_QTY = 100              # ⚠️ 더 이상 직접 쓰이지 않음(문서용) - 실제 매수수량은 get_trade_qty(INVERSE_SYMBOL)/TRADE_QTY_FALLBACK을 따른다 (2026-09-17)
INTRADAY_KOSPI200_BUY_QTY = 1               # ⚠️ 더 이상 직접 쓰이지 않음(문서용) - 실제 매수수량은 get_trade_qty(KOSPI200_SYMBOL)/TRADE_QTY_FALLBACK을 따른다 (2026-09-17)

# ============================================================


logging.basicConfig(
    handlers=[
        # ⭐ 2026-07-30: 기존 FileHandler(filename=...)는 그냥 계속 append만 해서
        # trading.log가 무한정 커졌다(하트비트만 4분마다 찍혀도 몇 달이면 상당한
        # 용량). 10MB마다 새 파일로 넘기고 과거 파일 5개까지만 보관하도록
        # RotatingFileHandler로 교체 (합쳐서 최대 약 60MB로 상한).
        logging.handlers.RotatingFileHandler(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "trading.log"),
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
    ],
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
console = logging.StreamHandler()
console.setLevel(logging.INFO)
console.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
logging.getLogger().addHandler(console)
logger = logging.getLogger("main")

# ⭐ 2026-08-03: logging의 %(asctime)s는 기본적으로 time.localtime()(시스템 로컬
# 타임존)을 쓴다 - 실행 환경이 UTC로 동작 중이면 trading.log의 모든 로그 시각이
# 실제 KST보다 9시간 늦게 찍혀 디버깅 시 혼란을 준다(이번 문제도 대시보드/로그
# 시각이 실제 체결시각과 9시간 어긋나 있어서 발견했다). 시스템 타임존과 무관하게
# 항상 KST로 찍히도록 converter를 고정한다(KST는 서머타임이 없어 +9시간 고정
# 오프셋으로 충분).
def _kst_log_time_converter(secs=None):
    return time.gmtime((secs if secs is not None else time.time()) + 9 * 3600)

logging.Formatter.converter = staticmethod(_kst_log_time_converter)   # staticmethod 필수: 함수 그대로 두면 self 가 첫 인자(secs)로 들어온다


def get_holding_qty(kis, symbol: str, force: bool = False) -> int:
    """
    현재 보유 수량(hldg_qty) 조회 (없으면 0). "얼마나 갖고 있는지" 표시/판단용.
    ⚠️ 매도 주문 수량 결정에는 이 값 대신 get_sellable_qty()를 써야 한다 -
    보유수량과 실제 매도가능수량(ord_psbl_qty)은 다를 수 있다(아래 참조).
    기본적으로 캐시된 잔고(get_balance_cached)를 사용해 동일 사이클 내 중복 API 호출을 줄인다.
    매도/매수 직후처럼 최신 값이 꼭 필요한 곳은 force=True로 호출한다.
    """
    balance = get_balance_cached(kis, force=force)
    holding = next((s for s in balance.stocks if s.symbol == symbol), None)
    return int(holding.qty) if holding else 0


def get_sellable_qty(kis, symbol: str, force: bool = False) -> int:
    """
    실제 매도 가능 수량(ord_psbl_qty) 조회 (없으면 0).

    ⭐ 2026-07-30: KIS 잔고조회 응답은 보유수량(hldg_qty)과 주문가능수량
    (ord_psbl_qty)을 별개 필드로 내려준다 - 담보/대여 등의 사유로 실제
    매도 가능한 수량이 보유수량보다 적을 수 있다. sell_all()이 hldg_qty
    기준으로 매도 주문을 내다가 "주문 가능한 수량을 초과했습니다"
    (msg_cd=APBK0400)로 거부된 사고가 있었던 원인이 이것이다.
    """
    balance = get_balance_cached(kis, force=force)
    holding = next((s for s in balance.stocks if s.symbol == symbol), None)
    return int(holding.orderable_qty) if holding else 0


def _resolve_actual_fill_price(kis, symbol: str, order, pre_order_price):
    """
    ⭐ 2026-08-03 신규: 체결 확인 "후" 실제 체결가를 최대한 정확히 구한다.

    기존 문제: buy_all_available_market()/sell_all()이 주문 "제출 전"에 조회한
    현재가(pre_order_price)를 그대로 "시가"이자 "체결가"로 대시보드에 표시했다.
    동시호가(단일가)는 제출 시점 호가와 실제 매칭가가 다를 수 있어(실측: 스냅샷
    99,650원 vs KIS 앱 실제 체결평균 99,655원) 오차가 있었다.

    우선순위:
      1) KIS 주문체결내역조회 응답에서 역산한 평균체결가(order.last_fill_result -
         kis_client_v2.check_order_filled() 참조). 이 API의 정확한 가격 필드명이
         100% 검증된 게 아니므로, 사전가와 30% 이상 벌어지면(필드 오인식 가능성)
         버리고 다음 단계로 넘어간다.
      2) 체결이 확인된 "직후" 다시 조회한 현재가 - 시장이 막 그 가격에 열렸으므로
         사전 스냅샷보다 훨씬 실제 체결가에 가깝다(새로운 API 필드에 의존하지
         않아 더 안전한 방법).
      3) 그래도 실패하면 None을 반환 - 호출부는 기존 사전 스냅샷 가격을 그대로
         쓰면 되므로 최악의 경우에도 지금보다 나빠지지 않는다.

    Returns:
        (actual_price, day_open_price) 튜플.

    ⭐⭐ 2026-08-06 신규: day_open_price(당일 실제 시가, stck_oprc)도 이 시점에
    같이 재조회해서 반환한다. sell_all()의 사전 스냅샷은 08:40(장 시작 전,
    09:00 동시호가 체결 전) 시점이라 그때 조회한 stck_oprc는 "오늘 시가"가 아직
    확정되기 전 값이라 신뢰할 수 없다(0이거나 전일값일 가능성이 있음 - 매수
    쪽은 09:00:05 이후 조회라 이 문제가 없지만, 매도 쪽은 이 사후 재조회가
    사실상 유일하게 신뢰할 수 있는 시점이다). avg_price 경로 성공 여부와
    무관하게 day_open_price는 항상 이 재조회값을 우선한다 - 이 함수가 호출되는
    시점 자체가 "체결 확인 후"라 시장이 이미 열려있는 게 보장되기 때문이다.
    재조회 자체가 실패하면 None(호출부가 사전 스냅샷 값을 그대로 유지한다).
    """
    day_open_price = None
    post_price = None
    try:
        price_data = _get_price_quick(kis, symbol)
        out = price_data.get("output", {}) or {}
        post_price = float(out.get("stck_prpr", 0)) or None
        day_open_price = float(out.get("stck_oprc", 0)) or None
    except Exception as e:
        logger.debug(f"체결 후 현재가/시가 재조회 실패(무시, 사전 스냅샷 값 유지): {e}")

    fill_result = getattr(order, "last_fill_result", None)
    if fill_result:
        avg = fill_result.get("avg_price")
        if avg and avg > 0:
            if pre_order_price and pre_order_price > 0 and not (0.7 * pre_order_price <= avg <= 1.3 * pre_order_price):
                logger.warning(
                    f"체결내역 평균가({avg:.0f})가 사전조회가({pre_order_price:.0f})와 크게 어긋남 - "
                    f"필드 오인식 가능성으로 무시하고 체결후 현재가 재조회로 대체"
                )
            else:
                return avg, day_open_price

    if post_price and post_price > 0:
        return post_price, day_open_price

    return None, day_open_price


def _attach_fill_status(kis, order, result: Optional[dict]) -> None:
    """체결 미확인(타임아웃) 시 한 번 더 조회해 주문번호/부분체결 수량/평균가를 result에 담는다(best-effort).
    이 정보로 호출부가 '미확정 주문'을 등록하고, 부분체결분은 바로 원장에 반영한다."""
    if result is None:
        return
    odno = getattr(order, "odno", None)
    result["odno"] = odno
    if not odno:
        return
    st = None
    try:
        st = kis.check_order_filled(odno, retries=1)
    except Exception as e:
        logger.debug(f"미확인 주문 {odno} 추가 조회 실패(마지막 확인 상태로 대체): {e}")
        st = getattr(order, "last_fill_result", None)   # ⭐ v5.23: wait_for_fill이 타임아웃 때 남긴 마지막 상태(부분체결 보존)
    if st:
        try:
            result["filled_qty"] = int(st.get("filled_qty") or 0)
            if st.get("avg_price"):
                result["avg_price"] = float(st["avg_price"])
        except (TypeError, ValueError) as e:
            logger.debug(f"미확인 주문 {odno} 상태 해석 실패(무시): {e}")


def _virtual_price(kis, symbol: str):
    sym_key = "kospi200" if symbol == KOSPI200_SYMBOL else "inverse"
    px = None
    try:
        out = (_get_price_quick(kis, symbol).get("output", {}) or {})
        px = float(out.get("stck_prpr", 0)) or None
    except Exception as e:
        logger.debug(f"[가상매매] {symbol} 현재가 조회 실패(마지막 가격 사용): {e}")
    px = px or _last_prices.get(sym_key)
    if px:
        _last_prices[sym_key] = px
    return px


def _virtual_fill(kis, symbol: str, side: str, qty, result: Optional[dict]) -> bool:
    """가상 체결: 실주문 없이 현재가로 즉시 전량 체결 처리한다(result 형식은 실주문과 동일)."""
    q = int(qty or 0)
    if result is not None:
        result.update({"qty": 0, "price": None, "filled": True})
    if q <= 0:
        return True
    px = _virtual_price(kis, symbol)
    if not px:
        if result is not None:
            result["filled"] = False
        logger.warning(f"[가상매매] {symbol} {side} 현재가를 알 수 없어 가상 체결 건너뜀")
        return False
    if result is not None:
        result.update({"qty": q, "price": px, "filled": True})
    logger.info(f"[가상매매] {symbol} {q}주 {'매수' if side == 'buy' else '매도'} @ {px:,.0f} (실주문 없음)")
    return True


# ---------------------------------------------------------------
# ⭐ 패치: 주문 접수 여부 불명(OrderAmbiguousError) 처리
# 타임아웃/연결오류/HTTP 5xx/ODNO 없는 성공 응답이면 서버가 주문을 접수했는지 알 수 없다. 이 상태에서
#  1) 주문내역(inquire-daily-ccld)에서 방금 낸 주문을 찾아 odno를 되살리면 정상 주문처럼 체결확인/미확정 추적을 이어간다.
#  2) 못 찾으면(매수만) 해당 종목의 신규 매수를 막는다 - 접수됐다면 원장 수량이 그대로라 다음 신호가 같은 매수를 또 낼 수 있다.
#     차단은 주문내역에서 뒤늦게 발견되거나, AMBIG_RELEASE_SEC 경과 후 조회가 성공했는데도 없을 때 풀린다.
#  매도는 차단하지 않는다: sell_all()이 매번 보유/매도가능수량을 새로 조회하므로 중복 매도는 수량 초과로 거절된다.
# 메모리에만 보관하므로 프로세스가 재시작되면 차단은 사라진다(그 경우 _ledger_reconcile/원장 대조에 의존).
# ---------------------------------------------------------------
AMBIG_RECOVER_TRIES = 3          # 주문내역 조회 시도 횟수(반영 지연 대비)
AMBIG_RECOVER_WAIT_SEC = 2       # 시도 간 대기
AMBIG_RELEASE_SEC = 600          # 이 시간이 지나도 주문내역에 없으면 \"접수 안 됨\"으로 보고 매수 차단 해제
_ambig_buys: dict = {}           # symbol -> {"qty", "ts", "since", "reason"}
_ambig_lock = threading.Lock()
AMBIG_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ambig_buys_state.json")
AMBIG_WARN_EVERY_SEC = 600       # 주문내역 조회가 계속 실패할 때 재알림 간격
_ambig_loaded = False


def _ambig_save() -> None:
    """⭐ v5.24: 접수 불명 매수 차단을 파일에 남겨 재시작 후에도 이어간다(원자적 저장)."""
    try:
        with _ambig_lock:
            snap = {sym: {"qty": r.get("qty"), "ts": r.get("ts"), "reason": r.get("reason"),
                          "since": (r["since"].isoformat() if hasattr(r.get("since"), "isoformat") else None),
                          "warned_ts": r.get("warned_ts", 0.0), "found": r.get("found")}
                    for sym, r in _ambig_buys.items()}
        _atomic_write_json(AMBIG_STATE_FILE, snap, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[주문복구] 접수 불명 매수 상태 저장 실패(메모리 차단은 유지): {e}")


def _ambig_load_once() -> None:
    global _ambig_loaded
    if _ambig_loaded:
        return
    _ambig_loaded = True
    try:
        if not os.path.exists(AMBIG_STATE_FILE):
            return
        with open(AMBIG_STATE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        with _ambig_lock:
            for sym, r in (raw or {}).items():
                if sym in _ambig_buys or not isinstance(r, dict):
                    continue
                since = None
                try:
                    since = datetime.fromisoformat(r["since"]) if r.get("since") else None
                except (TypeError, ValueError):
                    pass
                _ambig_buys[sym] = {"qty": int(r.get("qty") or 0), "ts": float(r.get("ts") or time.time()),
                                    "since": since, "reason": r.get("reason") or "복원",
                                    "warned_ts": float(r.get("warned_ts") or 0.0), "found": r.get("found")}
        if _ambig_buys:
            logger.warning(f"[주문복구] 재시작 전 접수 불명 매수 {list(_ambig_buys)} 복원 - 확인될 때까지 보류")
    except Exception as e:
        logger.warning(f"[주문복구] 접수 불명 매수 상태 복원 실패(무시): {e}")


def _recover_ambiguous_order(kis, err):
    """(상태, OrderResult|None). 상태: found / absent(조회는 됐으나 없음) / unknown(조회 실패)."""
    reached = False
    for i in range(AMBIG_RECOVER_TRIES):
        if i:
            time.sleep(AMBIG_RECOVER_WAIT_SEC)
        try:
            order = kis.find_recent_order(err.symbol, err.side, err.qty, err.since)
        except Exception as e:
            logger.warning(f"[주문복구] {err.symbol} 주문내역 조회 실패({i + 1}/{AMBIG_RECOVER_TRIES}): {e}")
            continue
        reached = True
        if order is not None:
            return "found", order
    return ("absent" if reached else "unknown"), None


def _handle_ambiguous_order(kis, err, label):
    """접수 여부 불명 주문을 복구한다. 복구되면 OrderResult, 아니면 None(매수는 해당 종목 차단 등록)."""
    side_kr = "매수" if err.side == "buy" else "매도"
    state, order = _recover_ambiguous_order(kis, err)
    if order is not None:
        logger.warning(f"[{label}] {err.symbol} {side_kr} 주문 접수 여부 불명({err.reason}) -> 주문내역에서 확인, 주문 {order.odno}로 이어서 처리")
        notify_alert("warning", f"{err.symbol} {side_kr} 주문 응답 이상({err.reason}) - 주문내역에서 {order.odno} 확인, 체결 추적 계속")
        return order
    if err.side == "buy":
        with _ambig_lock:
            _ambig_buys[err.symbol] = {"qty": err.qty, "ts": time.time(), "since": err.since, "reason": err.reason}
        _ambig_save()
        notify_alert("error", f"{err.symbol} 매수 {err.qty}주 접수 여부 불명({err.reason}, 주문내역 {('조회 실패' if state == 'unknown' else '없음')}) - "
                              f"확인될 때까지 이 종목 신규 매수 보류")
    else:
        notify_alert("error", f"{err.symbol} 매도 {err.qty}주 접수 여부 불명({err.reason}) - 계좌 잔고 확인 필요")
    logger.error(f"[{label}] {err.symbol} {side_kr} {err.qty}주 접수 여부 불명({err.reason}), 복구 실패({state})")
    return None


def _ambig_buy_blocked(kis, symbol: str, label: str) -> bool:
    """접수 여부 불명 매수가 있는 종목이면 True(이번 매수를 막는다). 주문내역에서 뒤늦게 발견되거나 시간이 지나면 해제."""
    _ambig_load_once()
    with _ambig_lock:
        rec = _ambig_buys.get(symbol)
    if not rec:
        return False
    age = time.time() - rec["ts"]
    if rec.get("found"):      # 뒤늦게 확인된 매수: 원장에 없으므로 '원장 리셋'(또는 계좌 전량청산) 전에는 풀지 않는다
        if time.time() - float(rec.get("warned_ts") or 0) >= AMBIG_WARN_EVERY_SEC:
            rec["warned_ts"] = time.time()
            notify_alert("error", f"{symbol} 매수 차단 중 - 주문 {rec['found']} {rec['qty']}주가 원장에 없습니다. 잔고 확인 후 '원장 리셋'")
            _ambig_save()
        return True
    try:
        order = kis.find_recent_order(symbol, "buy", rec["qty"], rec["since"])
    except Exception as e:
        logger.warning(f"[{label}] {symbol} 불명 매수 재확인 조회 실패 - 매수 계속 보류: {e}")
        # ⭐ v5.24: 조회가 계속 실패하면 조용히 영구 보류되므로 일정 간격으로 재알림한다(해제는 자동으로 하지 않음 - 중복매수 방지).
        if age >= AMBIG_RELEASE_SEC and time.time() - float(rec.get("warned_ts") or 0) >= AMBIG_WARN_EVERY_SEC:
            rec["warned_ts"] = time.time()
            notify_alert("error", f"{symbol} 접수 여부 불명 매수 {int(age // 60)}분째 주문내역 조회 실패 - 매수 보류 유지 중, 잔고·주문내역 수동 확인 필요")
            _ambig_save()
        return True
    if order is not None:
        with _ambig_lock:
            rec["found"], rec["warned_ts"] = str(order.odno), time.time()
        _ambig_save()
        logger.error(f"[{label}] {symbol} 불명 매수가 뒤늦게 주문내역에서 확인됨(주문 {order.odno}) - 원장 미반영, '원장 리셋' 전까지 매수 보류")
        notify_alert("error", f"{symbol} 접수 여부 불명이던 매수 {rec['qty']}주가 주문 {order.odno}로 확인됨 - 원장에 반영되지 않았습니다. 잔고 확인 후 '원장 리셋'을 눌러야 이 종목을 다시 매수합니다")
        return True
    if age >= AMBIG_RELEASE_SEC:
        with _ambig_lock:
            _ambig_buys.pop(symbol, None)
        _ambig_save()
        logger.warning(f"[{label}] {symbol} 불명 매수가 {int(age)}초간 주문내역에 없음 - 접수 안 된 것으로 보고 매수 차단 해제")
        notify_alert("warning", f"{symbol} 접수 여부 불명 매수가 {int(age // 60)}분간 주문내역에 없어 매수 보류를 해제했습니다")
        return False
    return True


def _ambig_unresolved(symbol: str) -> bool:
    """접수 여부를 아직 모르는 매수가 있는가(확인된 것은 계좌 잔고에 이미 들어 있어 매도 판정에는 지장이 없다)."""
    with _ambig_lock:
        r = _ambig_buys.get(symbol)
    return bool(r) and not r.get("found")


def _ambig_release_sold(kis, outcomes) -> None:
    """계좌 전량청산으로 보유가 0 이 된 종목은 늦게 확인된 매수의 차단을 푼다."""
    for symbol, ok in outcomes:
        with _ambig_lock:
            found = (_ambig_buys.get(symbol) or {}).get("found")
        if not (ok and found):
            continue
        try:
            if get_holding_qty(kis, symbol, force=True) > 0:
                continue
        except Exception as e:
            logger.warning(f"[주문복구] {symbol} 잔고 확인 실패 - 매수 차단 유지: {e}")
            continue
        with _ambig_lock:
            _ambig_buys.pop(symbol, None)
        _ambig_save()
        logger.warning(f"[주문복구] {symbol} 계좌 전량청산 확인 - 늦게 확인된 매수의 차단 해제")


def _unresolved_buy_exists(kis) -> bool:
    """아직 확정되지 않은 매수(미확정 주문 중 매수, 또는 접수 여부 불명 매수)가 있으면 True.
    종가 청산 완료 표시를 보류할 때 쓴다 - 이런 매수가 나중에 체결되면 오버나이트로 남는다.
    15:20 이후엔 매수 주문이 없어 _ambig_buy_blocked()가 불리지 않으므로, 여기서 불명 매수를 직접 재확인해 푼다
    (주문내역에서 발견되면 이번엔 True로 남기고, 다음 루프의 청산이 그 체결분까지 매도한다)."""
    with _ambig_lock:
        ambig_syms = list(_ambig_buys)
    for sym in ambig_syms:
        if _ambig_buy_blocked(kis, sym, "종가청산"):
            return True
    try:
        pend = _load_strategy_ledger(strict=True).get("pending") or []     # ⭐ v5.25: strict - v5.24에선 로더가 예외를 삼켜 아래 보수 처리가 동작하지 않았다
    except Exception as e:
        # ⭐ v5.24: 원장을 못 읽으면 "미확정 매수 없음"으로 단정하지 않는다(종가청산 완료 오표시 → 오버나이트 방지).
        logger.warning(f"[종가청산] 원장 pending 조회 실패 - 미확정 매수 있는 것으로 간주: {e}")
        return True
    return any(p.get("side") == "buy" for p in pend)


def sell_all(kis, symbol: str, label: str,
             max_qty: Optional[int] = None, tag: str = "", result: Optional[dict] = None,
             fill_timeout_sec: Optional[int] = None) -> bool:
    """
    보유 수량 전체를 시장가로 매도 (동시호가 시간대 접수 → 단일가 매매 편입). 체결 확인까지 대기.

    ⭐ 2026-09-21 신규 인자(모두 선택, 기본값이면 종전 동작 그대로):
      max_qty: 지정하면 계좌 보유수량이 더 많아도 최대 이 수량까지만 매도한다. 투자주체별
               (개인/외국인/기관) 독립 전략이 "자기 몫"만 팔고 다른 전략 몫은 건드리지 않게 하는 용도.
               (DRY_RUN에서는 계좌에 실제 보유가 없으므로 보유 조회를 건너뛰고 max_qty를 그대로 쓴다)
      tag:     대시보드 체결현황의 주문유형에 붙는 표시(예: "[개인]").
      result:  dict를 넘기면 {"qty": 실제 제출/체결 수량, "price": 체결가(추정), "filled": 체결확인 여부}를
               채워준다(원장/수익 계산용). 매도할 게 없으면 qty=0, filled=True.

    """
    if _virt_on():
        return _virtual_fill(kis, symbol, "sell", max_qty, result)
    _sig_dt = datetime.now(KST)   # ⭐ 2026-10-14: 체결로그용 신호(함수 진입) 시각
    if result is not None:
        result.update({"qty": 0, "price": None, "filled": True})
    if max_qty is not None and max_qty <= 0:
        return True
    _dry_capped = bool(DRY_RUN and max_qty is not None)
    # 매도 여부를 가르는 조회라 15초 캐시를 쓰지 않고 항상 최신값(force=True)을 본다.
    holding_qty = max_qty if _dry_capped else get_holding_qty(kis, symbol, force=True)
    if holding_qty <= 0:
        logger.info(f"[{label}] {symbol} 보유 수량 없음 - 매도 스킵")
        return True

    # ⭐ 2026-07-30: hldg_qty(보유수량)가 아니라 ord_psbl_qty(실제 매도가능수량)
    # 기준으로 매도 주문을 낸다. 둘이 다르면(담보/대여 등) 경고 로그를 남겨서
    # "일부만 매도됨"이 조용히 묻히지 않게 한다.
    qty = holding_qty if _dry_capped else get_sellable_qty(kis, symbol)
    if qty <= 0:
        logger.error(f"[{label}] {symbol} 보유수량 {holding_qty}주는 있으나 매도가능수량 0 - "
                      f"담보/대여 등으로 묶여있을 수 있음 - 매도 스킵(수동 확인 필요)")
        notify_alert("error", f"{symbol} 보유 {holding_qty}주, 매도가능수량 0 - 수동 확인 필요")
        return False
    if qty < holding_qty:
        logger.warning(f"[{label}] {symbol} 보유수량({holding_qty}주) > 매도가능수량({qty}주) - "
                        f"차이({holding_qty - qty}주)는 매도 제외하고 {qty}주만 매도 제출")
        notify_alert("warning", f"{symbol} 매도가능수량이 보유수량보다 적음: {qty}/{holding_qty}주만 매도")
    if max_qty is not None and qty > max_qty:
        logger.info(f"[{label}] {symbol} 계좌 매도가능 {qty}주 중 이 전략 몫 {max_qty}주만 매도")
        qty = max_qty
    if result is not None:      # 보유 중인데 매도가능수량이 모자라 이번에 못 내는 수량(원장에서 지우면 안 된다)
        result["locked"] = max(0, (holding_qty if max_qty is None else min(holding_qty, max_qty)) - qty)

    # ⭐ 2026-08-01: 대시보드 체결현황 카드(notify_trade)에 가격을 보여주려면
    # 필요 - 기존엔 이 함수에 가격 조회 자체가 없어 price=None이 항상 전송됐다.
    # ⭐ 2026-08-06: stck_oprc(당일 실제 시가)도 같은 응답에서 같이 뽑아서 보낸다 -
    # notify_trade() docstring 참조(매도는 08:40 제출이라 대체로 시가와 체결가가
    # 같지만, 항상 그렇다는 보장은 없어 실측값을 그대로 쓰는 게 더 정확하다).
    try:
        price_data = _get_price_quick(kis, symbol)
        out = price_data.get("output", {}) or {}
        current_price = float(out.get("stck_prpr", 0)) or None
        day_open_price = float(out.get("stck_oprc", 0)) or None
    except Exception as e:
        logger.debug(f"[{label}] {symbol} 현재가 조회 실패(체결현황 표시용, 매도 자체는 계속 진행): {e}")
        current_price = None
        day_open_price = None

    # ⭐ 2026-07-30: DRY_RUN이 선언만 되고 어디서도 실제로 체크되지 않아, DRY_RUN=True로
    # 바꿔도 실제 계좌로 주문이 그대로 나가는 상태였다("모의 실행"이 이름만 그럴 뿐 전혀
    # 작동하지 않는 안전장치였음). 여기서 실제로 분기해서 막는다.
    if DRY_RUN:
        logger.info(f"[{label}] [DRY_RUN] {symbol} {qty}주 매도 시뮬레이션(실제 주문 생략)")
        notify_trade(symbol, "sell", qty, price=current_price, order_type=f"시장가(DRY_RUN){tag}", odno=None,
                     day_open_price=day_open_price)
        if result is not None:
            result.update({"qty": qty, "price": current_price, "filled": True})
        return True

    logger.info(f"[{label}] {symbol} {qty}주 매도 주문 제출 (동시호가 시간대 시장가)")
    order = None
    try:
        order = place_sell_order(kis, symbol, qty=qty)
    except Exception as e:
        invalidate_balance_cache()
        logger.error(f"[{label}] {symbol} {qty}주 매도 주문 예외: {e}")
        if isinstance(e, OrderAmbiguousError):
            # ⭐ 패치: 접수 여부 불명 -> 주문내역에서 찾으면 odno를 되살려 정상 흐름으로 이어간다
            order = _handle_ambiguous_order(kis, e, label)
        else:
            notify_alert("error", f"{symbol} 매도 주문 예외: {str(e)[:100]}")
        if order is None:
            if result is not None:
                result.update({"qty": qty, "price": current_price, "filled": False})
                if isinstance(e, OrderAmbiguousError):
                    result["ambiguous"] = True
            return False
    _sub_dt = datetime.now(KST)
    if result is not None:
        # 접수 직후 odno/qty를 먼저 남긴다(filled=False). 이후 어떤 예외가 나도 호출부가 미확정 주문으로 추적할 수 있다
        # (종전엔 qty=0,filled=True 초기값만 남아 접수된 주문이 원장/미확정 어디에도 안 잡힐 수 있었다)
        result.update({"qty": qty, "price": current_price, "filled": False,
                       "odno": getattr(order, "odno", None)})
    invalidate_balance_cache()  # 주문 제출 → 잔고 변동 가능, 다음 조회는 신선한 값 사용
    notify_trade(symbol, "sell", qty, price=current_price, order_type=f"시장가{tag}",
                 odno=getattr(order, "odno", None), day_open_price=day_open_price)


    timeout_sec = FILL_CHECK_TIMEOUT_SEC if fill_timeout_sec is None else fill_timeout_sec

    try:
        filled = wait_for_fill(order, timeout_sec=timeout_sec,
                               poll_interval=FILL_CHECK_POLL_SEC)
    except Exception as e:
        # 주문은 이미 제출됨 - 예외로 주문번호를 잃지 않도록 미체결로 처리(호출부가 미확정 주문으로 추적)
        logger.error(f"[{label}] {symbol} 매도 체결확인 중 예외(미체결로 처리): {e}")
        filled = False
    invalidate_balance_cache()  # 체결 반영 후 구버전 잔고가 남지 않도록 재무효화
    if filled:
        logger.info(f"[{label}] {symbol} 매도 체결 확인")
        # ⭐ 2026-08-03: 사전 스냅샷 가격 대신 실제(추정) 체결가로 대시보드 표시 보정
        # ⭐ 2026-08-06: day_open_price도 함께 보정 - 매도는 사전 스냅샷을 08:40(개장 전)에
        # 찍어서 그 시점의 stck_oprc는 신뢰할 수 없다(_resolve_actual_fill_price() 참조).
        try:
            actual_price, fresh_day_open = _resolve_actual_fill_price(kis, symbol, order, current_price)
        except Exception as e:      # 체결은 확인됐다 - 보정 실패가 체결 결과(원장 반영)를 막으면 안 된다
            logger.debug(f"[{label}] {symbol} 체결가 보정 실패(사전 조회가 사용): {e}")
            actual_price, fresh_day_open = None, None
        final_price = actual_price or current_price
        price_changed = actual_price and (not current_price or abs(actual_price - current_price) > 1e-6)
        day_open_changed = fresh_day_open and (not day_open_price or abs(fresh_day_open - day_open_price) > 1e-6)
        if final_price and (price_changed or day_open_changed):
            logger.info(
                f"[{label}] {symbol} 대시보드 표시 보정: 체결가 {current_price} → {final_price:.0f}"
                + (f", 시가 {day_open_price} → {fresh_day_open:.0f}" if day_open_changed else "")
            )
            notify_trade_price_update(getattr(order, "odno", None), final_price,
                                      day_open_price=fresh_day_open)
        if result is not None:
            result.update({"qty": qty, "price": final_price or current_price, "filled": True,
                           "odno": getattr(order, "odno", None)})
    else:
        logger.warning(f"[{label}] ⚠️ {symbol} 매도 체결 미확인 (timeout) - 수동 확인 필요")
        if result is not None:
            result.update({"qty": qty, "price": current_price, "filled": False})
            _attach_fill_status(kis, order, result)
    _log_trade_exec("sell", symbol, label, tag, qty, current_price, order, filled, _sig_dt, _sub_dt, result)
    return filled



def buy_fixed_qty(kis, symbol: str, qty: int, label: str, tag: str = "",
                  result: Optional[dict] = None, fill_timeout_sec: Optional[int] = None) -> bool:
    """
    지정된 수량만큼 장중 시장가로 매수(동시호가 대기 없음 - 연속거래시간대 즉시체결용).
    sell_all()과 동일한 DRY_RUN/notify_trade/체결확인 패턴을 따른다.

    ⭐ 2026-09-21 신규 인자: tag(대시보드 주문유형 표시, 예 "[외국인]"), result(dict를 넘기면
    {"qty", "price"(체결가 추정), "filled"}를 채워준다 - 투자주체별 원장/수익 계산용).
    """
    # ⭐ 패치: 15:20:00 이후 신규 매수 차단(방어선). 호출부 시간 조건이 뚫려도 여기서 막는다.
    if _past_new_order_cutoff():
        logger.warning(f"[{label}] {symbol} {qty}주 매수 차단 - {NEW_ORDER_CUTOFF_HMS} 이후는 종가 동시호가라 "
                       f"신규 매수 금지(오버나이트 방지)")
        if result is not None:
            result.update({"qty": 0, "price": None, "filled": False})
        return False
    if _virt_on():
        return _virtual_fill(kis, symbol, "buy", qty, result)
    if not DRY_RUN and _ledger_broken():
        logger.warning(f"[{label}] {symbol} {qty}주 매수 차단 - 원장 손상(확인 후 '원장 리셋')")
        if result is not None:
            result.update({"qty": 0, "price": None, "filled": False})
        return False
    _sig_dt = datetime.now(KST)   # ⭐ 2026-10-14: 체결로그용 신호(함수 진입) 시각
    if result is not None:
        result.update({"qty": 0, "price": None, "filled": False})
    if qty <= 0:
        logger.info(f"[{label}] {symbol} 매수 수량 0 - 스킵")
        if result is not None:
            result["filled"] = True
        return True

    try:
        price_data = _get_price_quick(kis, symbol)
        out = price_data.get("output", {}) or {}
        current_price = float(out.get("stck_prpr", 0)) or None
    except Exception as e:
        logger.debug(f"[{label}] {symbol} 현재가 조회 실패(체결현황 표시용, 매수 자체는 계속 진행): {e}")
        current_price = None

    if DRY_RUN:
        logger.info(f"[{label}] [DRY_RUN] {symbol} {qty}주 매수 시뮬레이션(실제 주문 생략)")
        notify_trade(symbol, "buy", qty, price=current_price, order_type=f"시장가(DRY_RUN){tag}", odno=None)
        if result is not None:
            result.update({"qty": qty, "price": current_price, "filled": True})
        return True

    # ⭐ 패치: 이전에 접수 여부가 불명했던 매수가 이 종목에 남아 있으면 같은 매수를 다시 내지 않는다.
    if _ambig_buy_blocked(kis, symbol, label):
        logger.warning(f"[{label}] {symbol} {qty}주 매수 보류 - 접수 여부 불명 매수 확인 필요")
        if result is not None:
            result.update({"qty": qty, "price": current_price, "filled": False, "ambiguous": True})
        return False
    logger.info(f"[{label}] {symbol} {qty}주 매수 주문 제출 (장중 시장가)")
    order = None
    try:
        order = place_buy_order(kis, symbol, qty=qty, ord_dvsn="01")
    except Exception as e:
        invalidate_balance_cache()
        logger.error(f"[{label}] {symbol} {qty}주 매수 주문 예외: {e}")
        if isinstance(e, OrderAmbiguousError):
            # ⭐ 패치: 접수 여부 불명 -> 주문내역 확인, 못 찾으면 이 종목 신규 매수 보류 등록
            order = _handle_ambiguous_order(kis, e, label)
        else:
            notify_alert("error", f"{symbol} 매수 주문 예외: {str(e)[:100]}")
        if order is None:
            if result is not None:
                result.update({"qty": qty, "price": current_price, "filled": False})
                if isinstance(e, OrderAmbiguousError):
                    result["ambiguous"] = True
            return False
    _sub_dt = datetime.now(KST)
    if result is not None:
        # 접수 직후 odno/qty를 먼저 남긴다(filled=False) - 이후 예외가 나도 호출부가 미확정 주문으로 추적할 수 있다
        result.update({"qty": qty, "price": current_price, "filled": False,
                       "odno": getattr(order, "odno", None)})
    invalidate_balance_cache()  # 주문 제출 → 잔고 변동 가능, 다음 조회는 신선한 값 사용
    notify_trade(symbol, "buy", qty, price=current_price, order_type=f"시장가{tag}",
                 odno=getattr(order, "odno", None))

    try:
        filled = wait_for_fill(order, timeout_sec=(FILL_CHECK_TIMEOUT_SEC if fill_timeout_sec is None else fill_timeout_sec),
                               poll_interval=FILL_CHECK_POLL_SEC)
    except Exception as e:
        logger.error(f"[{label}] {symbol} 매수 체결확인 중 예외(미체결로 처리): {e}")
        filled = False
    invalidate_balance_cache()  # 체결 반영 후 구버전 잔고가 남지 않도록 재무효화
    if filled:
        logger.info(f"[{label}] {symbol} 매수 체결 확인")
        # ⭐ 2026-09-21: 수익 계산용 실제(추정) 체결가 - sell_all()과 같은 방식으로 보정한다.
        final_price = current_price
        try:
            actual_price, fresh_day_open = _resolve_actual_fill_price(kis, symbol, order, current_price)
            final_price = actual_price or current_price
            if final_price and actual_price and (not current_price or abs(actual_price - current_price) > 1e-6):
                notify_trade_price_update(getattr(order, "odno", None), final_price, day_open_price=fresh_day_open)
        except Exception as e:
            logger.debug(f"[{label}] {symbol} 체결가 보정 실패(사전 조회가 사용): {e}")
        if result is not None:
            result.update({"qty": qty, "price": final_price, "filled": True,
                           "odno": getattr(order, "odno", None)})
    else:
        logger.warning(f"[{label}] ⚠️ {symbol} 매수 체결 미확인 (timeout) - 수동 확인 필요")
        if result is not None:
            result.update({"qty": qty, "price": current_price, "filled": False})
            _attach_fill_status(kis, order, result)
    _log_trade_exec("buy", symbol, label, tag, qty, current_price, order, filled, _sig_dt, _sub_dt, result)
    return filled


# ---------------------------------------------------------------
# 개인매매동향 장중 전략 상태 영구 저장 (재시작 시 매매간격 유지)
# ---------------------------------------------------------------
INTRADAY_STATE_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "intraday_trend_state.json"
)


def _new_strategy_state() -> dict:
    # last_value=가장 최근 측정값(표시용), signal_base=신호 판정 기준값(최소 변화량 이상 변했을 때만 갱신)
    return {"last_value": None, "prev_value": None, "direction": None, "last_checked_slot": None,
            "signal_base": None}


def _new_intraday_state(today_str=None, final_sell_done_date=None) -> dict:
    """⭐ 2026-09-21: 투자주체별(개인/외국인/기관) 상태를 strategies 아래에 둔다.
    last_check_ts/final_sell_done_date는 세 주체 공통이다(한 번의 조회로 셋을 함께 측정).
    ⭐ 2026-09-26 신규: idx_momentum(전략5)의 당일 지수 최저가/진입후 최고가도 날짜가
    바뀌면(이 함수가 다시 불리면) 함께 초기화된다."""
    return {"date": today_str, "last_check_ts": 0.0, "final_sell_done_date": final_sell_done_date,
            "global_last_ts": 0.0,     # ⭐ 2026-10-16: 공통 매매간격 신호를 마지막으로 판정한 시각
            "mode_eval": {},           # ⭐ 2026-10-16: 방식별 간격을 쓰는 방식의 {last_ts, last, bases}
            "price_last_ts": {},       # ⭐ v5.27(E2): 지수반등/S5U 자기 간격 타이머({mode: ts}) - 저장만 되고 복원이 빠져 무시되던 것
            "strategies": {k: _new_strategy_state() for k in STRATEGY_KEYS},
            "idx_momentum": {"day_low": None, "entry_high": None},
            "s5u": {"open": None, "day_low": None, "entry_high": None, "entry_idx": None, "rearmed": False}}


def _load_intraday_state() -> dict:
    """개인/외국인/기관 장중 전략 상태(직전 조회값/마지막 체크시각/당일청산완료여부)를 복원한다.
    파일이 없거나 손상됐으면 초기 상태로 시작한다. 예전 형식(개인만 최상위에 last_value 등을
    가진 파일)은 자동으로 strategies.personal로 옮겨 읽는다."""
    default = _new_intraday_state()
    try:
        if os.path.exists(INTRADAY_STATE_FILE):
            with open(INTRADAY_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            default["date"] = raw.get("date")
            default["last_check_ts"] = raw.get("last_check_ts", 0.0) or 0.0
            default["global_last_ts"] = raw.get("global_last_ts", default["last_check_ts"]) or 0.0
            if isinstance(raw.get("mode_eval"), dict):
                default["mode_eval"] = raw["mode_eval"]
            if isinstance(raw.get("price_last_ts"), dict):   # ⭐ v5.27(E2)
                default["price_last_ts"] = raw["price_last_ts"]
            default["final_sell_done_date"] = raw.get("final_sell_done_date")
            strat_raw = raw.get("strategies")
            if isinstance(strat_raw, dict):
                for k in STRATEGY_KEYS:
                    if isinstance(strat_raw.get(k), dict):
                        default["strategies"][k].update(
                            {kk: strat_raw[k].get(kk) for kk in ("last_value", "prev_value", "direction", "last_checked_slot", "signal_base")})
            elif "last_value" in raw:   # 구버전(개인 전용) 파일 마이그레이션
                for kk in ("last_value", "prev_value", "direction", "last_checked_slot"):
                    default["strategies"]["personal"][kk] = raw.get(kk)
            im_raw = raw.get("idx_momentum")
            if isinstance(im_raw, dict):
                default["idx_momentum"]["day_low"] = im_raw.get("day_low")
                default["idx_momentum"]["entry_high"] = im_raw.get("entry_high")
            su_raw = raw.get("s5u")
            if isinstance(su_raw, dict):
                for _kk in ("open", "day_low", "entry_high", "entry_idx"):
                    default["s5u"][_kk] = su_raw.get(_kk)
                default["s5u"]["rearmed"] = bool(su_raw.get("rearmed"))   # ⭐ v5.27(E3)
    except Exception as e:
        logger.warning(f"[투자주체매매동향] 상태 복원 실패 (초기화된 상태로 시작): {e}")
    return default


def _save_intraday_state(state: dict) -> None:
    try:
        _atomic_write_json(INTRADAY_STATE_FILE, state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[개인매매동향] 상태 저장 실패 (무시하고 계속 진행): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-09-21 신규: 대시보드 "개인매수/지수" 그래프용 당일 체크 이력
# 자동 체크(intraday_trend_check_and_trade)가 성공할 때마다 (시각, 개인 순매수 누적,
# 코스피 지수) 한 점씩 쌓는다. 매매 판단용 상태파일(intraday_trend_state.json)과
# 분리된 별도 파일이라 이 이력이 매매 로직에 영향을 주지 않는다. 날짜가 바뀌면 자동 초기화.
# ---------------------------------------------------------------
INTRADAY_HISTORY_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "intraday_history.json"
)
DASHBOARD_INVESTOR_HISTORY_URL = DASHBOARD_BASE_URL + "/api/investor_trend/history"
INTRADAY_INDEX_CODE = "0001"   # 코스피 종합 지수
INTRADAY_HISTORY_MAX_POINTS = 400


def _load_intraday_history(today_str: str) -> dict:
    try:
        if os.path.exists(INTRADAY_HISTORY_FILE):
            with open(INTRADAY_HISTORY_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("points"), list):
                return raw
    except Exception as e:
        logger.warning(f"[개인매매동향] 체크 이력 복원 실패 (빈 이력으로 시작): {e}")
    return {"date": today_str, "points": []}


# ⭐ 2026-09-23 신규: 지수(idx) 움직임과 개인/외국인/기관(prsn/frgn/orgn) 움직임의
# "유사도"를 실시간으로 대시보드에 보여달라는 요청. 체크가 하루 5회(목표시각 방식)뿐이라
# 표본이 적으므로, 표본이 적어도 안정적인 "방향 일치율"(같은 구간에서 지수와 해당 주체가
# 같은 방향으로 움직인 비율) 방식을 쓴다 - 사용자가 상관계수 대신 이 방식을 선택함.
# 각 체크 시점 간 연속 구간(step)마다 지수 등락 방향과 해당 주체 순매수 증감 방향을
# 비교하고, 둘 중 하나라도 변화가 0(보합)인 구간은 "방향이 없다"고 보고 분모에서 제외한다.
# 유효 구간이 하나도 없으면(체크 1회뿐이거나 전부 보합) None을 반환해 대시보드가
# "데이터 부족"으로 표시하게 한다. 개인/외국인/기관을 지수와 각각 따로 비교한다
# (세 지표를 합친 종합 유사율은 만들지 않음 - 사용자 선택).
# ⭐ 유사율 필터 최적화(2026-09-28 데이터 기준): 직전 1분 표본끼리 비교하면 노이즈가 커서 방향 일치율이
# 50% 근처로 눌린다(외국인 1분 51% → 6~9분 57~60%). 그래서 "약 N분 전 표본 대비 변화"로 비교한다.
# 0 또는 1이면 예전 방식(직전 표본 대비)으로 되돌아간다.
SIMILARITY_STEP_MIN = 6
SIMILARITY_STEP_TOL_SEC = 90  # N분 전 표본을 찾을 때 허용하는 시각 오차


def _sim_t_to_sec(t) -> Optional[int]:
    try:
        hh, mm, ss = str(t).split(":")
        return int(hh) * 3600 + int(mm) * 60 + int(ss)
    except Exception:
        return None


def _compute_investor_similarity(points: list) -> dict:
    result = {k: None for k in STRATEGY_KEYS}
    if not points or len(points) < 2:
        return result
    hist_key_of = {"personal": "prsn", "personal_rev": "prsn", "foreign": "frgn", "institution": "orgn"}
    # 미발표 표본 제외: 장 초반 세 주체가 모두 0이면 아직 집계 전이라, 첫 발표값이 가짜 큰 변화로 잡힌다.
    points = [p for p in points
              if not (p.get("prsn") == 0 and p.get("frgn") == 0 and p.get("orgn") == 0)]
    if len(points) < 2:
        return result
    step_sec = int(SIMILARITY_STEP_MIN) * 60 if SIMILARITY_STEP_MIN and SIMILARITY_STEP_MIN > 1 else 0
    secs = [_sim_t_to_sec(p.get("t")) for p in points]
    use_lookback = bool(step_sec) and all(x is not None for x in secs)

    # 비교쌍 (이전 표본 index, 현재 표본 index) 목록을 한 번만 만든다.
    pairs = []
    if use_lookback:
        j = 0
        for i in range(1, len(points)):
            target = secs[i] - step_sec
            while j + 1 < i and secs[j + 1] <= target:
                j += 1
            # j는 target 이하인 마지막 표본; 바로 다음 표본이 더 가까우면 그쪽을 쓴다.
            cand = [c for c in (j, j + 1) if 0 <= c < i]
            if not cand:
                continue
            best = min(cand, key=lambda c: abs(secs[c] - target))
            if abs(secs[best] - target) <= SIMILARITY_STEP_TOL_SEC:
                pairs.append((best, i))
    else:
        pairs = [(i - 1, i) for i in range(1, len(points))]

    for strat_key, hist_key in hist_key_of.items():
        matches = 0
        valid_steps = 0
        for a, b in pairs:
            prev_idx = points[a].get("idx")
            prev_val = points[a].get(hist_key)
            cur_idx = points[b].get("idx")
            cur_val = points[b].get(hist_key)
            if prev_idx is None or prev_val is None or cur_idx is None or cur_val is None:
                continue
            d_idx = cur_idx - prev_idx
            d_val = (cur_val - prev_val) * STRATEGY_SIGN.get(strat_key, 1)
            if d_idx != 0 and d_val != 0:
                valid_steps += 1
                if (d_idx > 0) == (d_val > 0):
                    matches += 1
        result[strat_key] = round(matches / valid_steps * 100, 1) if valid_steps > 0 else None
    return result


def _latest_similarity_pct() -> dict:
    """지금 시점의 유사도(개인/외국인/기관 각각, 지수와의 방향 일치율)를 계산해 돌려준다.
    intraday_similarity_history_YYYY-MM-DD.json(오늘자, 1분 고정 간격 표본, API 호출 없이 로컬 파일만 읽음)과
    대시보드에서 고른 측정 기간(get_similarity_period())을 기준으로 한다. 계산 실패 시
    전부 None을 돌려준다(호출부가 예외 처리를 따로 안 해도 되게)."""
    try:
        today_str = datetime.now(KST).date().isoformat()
        hist = _load_similarity_history(today_str)
        period = get_similarity_period()
        points = _similarity_points_in_period(hist.get("points", []), period)
        return _compute_investor_similarity(points)
    except Exception as e:
        logger.debug(f"[유사도] 유사율 계산 실패 (무시): {e}")
        return {k: None for k in STRATEGY_KEYS}


def _latest_similarity_sample_time() -> Optional[str]:
    """⭐ 2026-09-23 신규: 유사율(similarity_pct) 계산에 쓰인 표본 중 가장 최근 표본의
    수집 시각("HH:MM:SS")을 돌려준다. 대시보드에 "이 유사율이 언제 기준으로 계산됐는지"
    표시하기 위함 - _latest_similarity_pct()와 동일한 필터(기간설정)를 거친 표본 기준이라
    두 값이 항상 같은 표본 집합을 가리킨다. 표본이 없으면(장 시작 전/데이터 없음) None."""
    try:
        today_str = datetime.now(KST).date().isoformat()
        hist = _load_similarity_history(today_str)
        period = get_similarity_period()
        points = _similarity_points_in_period(hist.get("points", []), period)
        if not points:
            return None
        return str(points[-1].get("t") or "") or None
    except Exception as e:
        logger.debug(f"[유사도] 마지막 표본 시각 조회 실패 (무시): {e}")
        return None


def _latest_similarity_pct2() -> dict:
    """⭐ 2026-09-23 신규: 기간2(화면 비교/모니터링 전용) 버전의 _latest_similarity_pct().
    실제 매매에는 전혀 쓰이지 않는다(get_similarity_period2().enabled가 꺼져 있으면 전부
    None). 표본 이력(intraday_similarity_history_YYYY-MM-DD.json)은 기간1과 동일한 것을 공유하고,
    필터링 구간(최근 N분)만 기간2 설정을 따로 쓴다."""
    try:
        period2 = get_similarity_period2()
        if not period2.get("enabled"):
            return {k: None for k in STRATEGY_KEYS}
        today_str = datetime.now(KST).date().isoformat()
        hist = _load_similarity_history(today_str)
        points = _similarity_points_in_period(hist.get("points", []), {"mode": "custom", "minutes": period2.get("minutes")})
        return _compute_investor_similarity(points)
    except Exception as e:
        logger.debug(f"[유사도] 기간2 유사율 계산 실패 (무시): {e}")
        return {k: None for k in STRATEGY_KEYS}


def _latest_similarity_sample_time2() -> Optional[str]:
    """⭐ 2026-09-23 신규: 기간2 버전의 _latest_similarity_sample_time()."""
    try:
        period2 = get_similarity_period2()
        if not period2.get("enabled"):
            return None
        today_str = datetime.now(KST).date().isoformat()
        hist = _load_similarity_history(today_str)
        points = _similarity_points_in_period(hist.get("points", []), {"mode": "custom", "minutes": period2.get("minutes")})
        if not points:
            return None
        return str(points[-1].get("t") or "") or None
    except Exception as e:
        logger.debug(f"[유사도] 기간2 마지막 표본 시각 조회 실패 (무시): {e}")
        return None


# ⭐ 표시 전용 유지 캐시: 유사율/체크시간이 일시적으로 None(표본 읽기 실패·구간 밖 등)으로 계산돼도
# 대시보드에는 "다음 갱신 때까지" 마지막 정상값을 계속 보여준다. 날짜가 바뀌면 초기화.
# ⚠️ 매매 판단(_latest_similarity_pct 직접 호출부)에는 쓰지 않는다 - 오래된 값으로 매매하지 않기 위함.
_sim_display_hold = {"date": None, "pct": {}, "time": None, "pct2": {}, "time2": None}
# ⭐ 2026-09-29 수정: 유지값이 메모리에만 있어 프로세스 재시작(Termux 종료 등) 시 사라져 대시보드에
# "데이터 부족 / -"가 뜨던 문제 → 파일에도 저장하고 재시작 시 같은 날짜면 복원한다(표시 전용).
SIM_DISPLAY_HOLD_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "similarity_display_hold.json"
)
_sim_display_hold_loaded = False


def _load_sim_display_hold(today_str: str) -> None:
    global _sim_display_hold_loaded
    _sim_display_hold_loaded = True
    try:
        if os.path.exists(SIM_DISPLAY_HOLD_FILE):
            with open(SIM_DISPLAY_HOLD_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str:
                _sim_display_hold.update({
                    "date": today_str,
                    "pct": dict(raw.get("pct") or {}),
                    "time": raw.get("time"),
                    "pct2": dict(raw.get("pct2") or {}),
                    "time2": raw.get("time2"),
                })
    except Exception as e:
        logger.debug(f"[유사도] 표시 유지값 복원 실패 (무시): {e}")


def _save_sim_display_hold() -> None:
    try:
        _atomic_write_json(SIM_DISPLAY_HOLD_FILE, _sim_display_hold, ensure_ascii=False)
    except Exception as e:
        logger.debug(f"[유사도] 표시 유지값 저장 실패 (무시): {e}")


def _hold_similarity_for_display(pct: dict, stime, pct2: dict, stime2):
    today_str = datetime.now(KST).date().isoformat()
    h = _sim_display_hold
    if not _sim_display_hold_loaded:
        _load_sim_display_hold(today_str)
    if h["date"] != today_str:
        h.update({"date": today_str, "pct": {}, "time": None, "pct2": {}, "time2": None})
    _before = json.dumps(h, sort_keys=True, ensure_ascii=False)
    out_pct = {}
    for k in STRATEGY_KEYS:
        v = (pct or {}).get(k)
        if v is not None:
            h["pct"][k] = v
        out_pct[k] = h["pct"].get(k)
    if stime:
        h["time"] = stime
    # 기간2는 꺼져 있으면(enabled=False) 원래대로 None을 그대로 보내 "사용 안 함"이 표시되게 한다.
    try:
        sim2_on = bool(get_similarity_period2().get("enabled"))
    except Exception:
        sim2_on = False
    out_pct2 = {}
    for k in STRATEGY_KEYS:
        v = (pct2 or {}).get(k)
        if not sim2_on:
            h["pct2"].pop(k, None)
            out_pct2[k] = None
            continue
        if v is not None:
            h["pct2"][k] = v
        out_pct2[k] = h["pct2"].get(k)
    if not sim2_on:
        h["time2"] = None
        out_time2 = None
    else:
        if stime2:
            h["time2"] = stime2
        out_time2 = h["time2"]
    if json.dumps(h, sort_keys=True, ensure_ascii=False) != _before:
        _save_sim_display_hold()
    return out_pct, h["time"], out_pct2, out_time2


def _similarity_gate_ok(key: str, similarity_pct: dict, threshold: float) -> bool:
    """⭐ 2026-09-26 신규: 한 주체(key)의 유사율이 리더선정 임계값(threshold, 0.0~1.0) 이상인지.
    측정중/데이터부족(None)이면 False - 모든 전략 공통 게이트로 쓴다."""
    val = similarity_pct.get(key)
    return val is not None and val >= threshold * 100.0


def _select_similarity_top_key(similarity_pct: dict, threshold: float = None) -> Optional[str]:
    """개인/개인반전/외국인/기관 중 유사도(similarity_pct)가 가장 높은 주체의 key를 고른다.
    전부 None(유사도 계산 불가/표본 부족)이면 None. 동률이면 STRATEGY_KEYS 순서상 먼저인 쪽.
    ⭐ 2026-09-26 신규: threshold(0.0~1.0, 대시보드 수동 설정, 기본 SIMILARITY_LEADER_THRESHOLD_DEFAULT)
    미만이면 가장 높아도 리더로 고르지 않는다(데이터부족과 동일 취급 - None 반환)."""
    if threshold is None:
        threshold = SIMILARITY_LEADER_THRESHOLD_DEFAULT
    min_pct = threshold * 100.0
    best_key, best_val = None, None
    for key in STRATEGY_KEYS:       # ⭐ 2026-10-12: 개인반전도 유사도 최고(자동) 후보에 포함
        val = similarity_pct.get(key)
        if val is None:
            continue
        if best_val is None or val > best_val:
            best_key, best_val = key, val
    if best_val is not None and best_val < min_pct:
        return None
    return best_key


def _append_intraday_history(now: datetime, values: dict, index_value) -> None:
    """⭐ 2026-09-21: 개인(prsn)/외국인(frgn)/기관(orgn) 누적 순매수와 지수(idx)를 한 점으로 기록.
    ⭐ 2026-09-22: 값의 단위가 수량→금액(원)으로 바뀌었을 뿐 저장 구조는 동일하다."""
    try:
        hist = _load_intraday_history(now.date().isoformat())
        hist["points"].append({
            "t": now.strftime("%H:%M:%S"),
            "prsn": values.get("personal"),
            "frgn": values.get("foreign"),
            "orgn": values.get("institution"),
            "idx": index_value,
        })
        hist["points"] = hist["points"][-INTRADAY_HISTORY_MAX_POINTS:]
        _atomic_write_json(INTRADAY_HISTORY_FILE, hist, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[개인매매동향] 체크 이력 저장 실패 (무시하고 계속 진행): {e}")


def _push_intraday_history() -> None:
    """당일 체크 이력을 대시보드 그래프로 보낸다(로컬 파일만 읽음, KIS 호출 없음).
    체크 직후와 update_dashboard() 주기(대시보드 서버가 재시작돼도 복구)에 호출된다."""
    if _dashboard_recently_failed("push_history"):             # ⭐ v5.27: 대시보드 장애 중 체크마다 3초씩 막지 않는다
        return
    try:
        today_str = datetime.now(KST).date().isoformat()
        hist = _load_intraday_history(today_str)
        requests.post(DASHBOARD_INVESTOR_HISTORY_URL, json=hist,
                      headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
    except Exception as e:
        _mark_dashboard_failed("push_history")
        logger.debug(f"[개인매매동향] 체크 이력 대시보드 전송 실패(무시): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-09-23 신규: 유사도 전용 표본 이력 - 위 intraday_history.json(그래프용, 매매간격
# 주기로 쌓임)과 완전히 분리된 별도 파일이다. 매매간격을 얼마로 잡든 유사도 표본은 항상
# SIMILARITY_SAMPLE_INTERVAL_SEC(1분) 고정 간격으로 여기에 쌓인다. 형식은 intraday_history.json과
# 유사하되(t/prsn/frgn/orgn/idx) 백테스트용으로 KOSPI200/인버스 ETF 현재가(k200/inv)가
# 추가돼 있다.
# ⭐ 2026-09-24 변경: 하루치를 단일 파일(intraday_similarity_history.json)에 쌓고 날짜가
# 바뀌면 덮어써서 지우던 방식 → 일자별 파일(intraday_similarity_history_YYYY-MM-DD.json)로
# 변경. 날짜가 바뀌면 새 파일이 만들어지고 지난 날짜 파일은 그대로 남는다(백테스트용 누적).
# 파일 형식은 기존과 동일({"date": ..., "points": [...]})이라 유사도 계산 로직은 그대로다.
INTRADAY_SIMILARITY_HISTORY_PREFIX = "intraday_similarity_history_"
INTRADAY_SIMILARITY_HISTORY_LEGACY_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "intraday_similarity_history.json"
)  # 구버전 단일 파일 - 최초 1회 일자별 파일로 이전 후 삭제(_migrate_legacy_similarity_history)
SIMILARITY_HISTORY_MAX_POINTS = 600  # 하루(파일 1개)당 최대 표본 수. 1분 간격 × 09:00~15:30(390분) + 여유분
SIMILARITY_HISTORY_KEEP_DAYS = 0     # 일자별 파일 보관 일수. 0=삭제 안 함(전부 보관). 예: 30이면 30일 넘은 파일 자동 삭제
_sim_legacy_migrated = False
_sim_cleanup_done_date = None


def _similarity_history_path(date_str: str) -> str:
    return os.path.join(
        DAY_DIR,
        f"{INTRADAY_SIMILARITY_HISTORY_PREFIX}{date_str}.json",
    )


# ⭐ 2026-10-14 신규: 저장 방식 변경. 매 표본마다 하루치 JSON 전체를 다시 쓰던 방식(쓰는 도중 프로세스가 죽으면 파일 손상,
# 필드가 늘수록 쓰기량 증가) -> 일자별 JSONL 저널(intraday_similarity_history_YYYY-MM-DD.jsonl)에 "한 줄 추가"로 바꾼다.
#   - 저널이 원본(source of truth). 한 줄 = 표본 1개 / {"_meta": {...}}(meta 변경 시) / {"_schema": ...}(파일 첫 줄).
#   - 읽을 때 깨진 줄(강제종료로 잘린 마지막 줄 등)은 그 줄만 건너뛴다. 저장 실패한 줄은 메모리에 보관했다가 다음 표본 때 재시도한다.
#   - 외부 백테스트/분석 도구 호환을 위해 기존 .json 스냅샷({"date","schema","meta","points"})도 계속 만든다:
#     SIM_SNAPSHOT_EVERY개 표본마다 + 장 종료 무렵(SIM_SNAPSHOT_FROM 이후) 매 표본. 장 중에는 최대 그만큼 뒤처질 수 있다.
#   - 기존 .json만 있는 날(장중 배포)은 첫 읽기 때 그 점들로 저널을 만들어 이어 쓴다.
SIM_SNAPSHOT_EVERY = 10
SIM_SNAPSHOT_FROM = "15:28:00"
_journal_bad_seen = {}
# 저널별 저장 상태: pending=저장 실패해 재시도 대기 중인 줄(최대 50), fail=연속 실패 횟수, spill_checked=스필 파일 확인 여부
_sim_jstate = {"pending": [], "fail": 0, "spill_checked": None}
_slow_jstate = {"pending": [], "fail": 0, "spill_checked": None}


def _spill_path(label: str) -> str:
    # 저장 실패(디스크 가득 등) 때 대기 줄을 다른 파일시스템(임시폴더)에 한 번 더 남겨, 그 사이 프로세스가 재시작돼도 복구한다.
    return os.path.join(tempfile.gettempdir(), f"kis_pending_{label}.json")


def _spill_write(label: str, path: str, lines: list) -> bool:
    """v5.32: 스필 파일을 임시파일+os.replace 로 원자적으로 기록(쓰다 죽어도 이전 스필이나 완전한 새 스필 중 하나만 남는다). fsync 없음(멈춘 디스크와 다른 곳)."""
    try:
        _atomic_write_text(_spill_path(label), json.dumps({"path": path, "lines": lines}, ensure_ascii=False), fsync=False)
        return True
    except Exception as _e:
        logging.getLogger("main").debug(f"[스필 기록 실패(무시)] {_e!r}")
        return False


def _journal_commit(path: str, new_lines: list, schema_obj, st: dict, label: str, existing_ts: set) -> bool:
    """저널에 줄 추가. 대기 줄(실패분/재시작 전 스필)을 먼저 함께 쓰고, _meta 줄은 마지막 것만 남긴다. 성공 True."""
    st["path"], st["label"], st["schema"] = path, label, schema_obj      # ⭐ v5.30: 저장 스레드의 유휴 재시도용
    st["last_try"] = time.time()
    if st["spill_checked"] != path:
        try:
            sp = _spill_path(label)
            if os.path.exists(sp):
                try:
                    with open(sp, "r", encoding="utf-8") as f:
                        d = json.load(f)
                except ValueError as _je:      # v5.32: 손상 스필 - 옮겨 두고 계속(종전: 한 번 실패하면 복구 시도 자체가 끝났다)
                    d = {}
                    try:
                        os.replace(sp, sp + ".corrupt")
                    except OSError:
                        pass
                    logger.warning(f"[{label}] 스필 파일 손상 - {os.path.basename(sp)}.corrupt 로 옮김: {_je}")
                if isinstance(d, dict) and d.get("path") == path:
                    _rec = []
                    for ln in d.get("lines") or []:
                        try:
                            r = json.loads(ln)
                        except ValueError:
                            continue
                        if isinstance(r, dict) and "t" in r and r["t"] in existing_ts:
                            continue     # 이미 저널에 들어간 점(스필 삭제 직전에 죽은 경우) 중복 제거
                        _rec.append(ln)
                    st["pending"][:0] = _rec
                    if _rec:
                        logger.info(f"[{label}] 재시작 전 미저장 {len(_rec)}줄 복구")
            st["spill_checked"] = path       # v5.32: 확인에 성공했을 때만 표시
        except Exception as e:
            logger.debug(f"[{label}] 스필 파일 확인 실패(다음 저장 때 재시도): {e}")
    first = not os.path.exists(path)
    merged = st["pending"] + new_lines
    last_meta = max((i for i, ln in enumerate(merged) if ln.startswith('{"_meta"')), default=None)
    merged = [ln for i, ln in enumerate(merged) if not ln.startswith('{"_meta"') or i == last_meta]
    if first and schema_obj is not None:
        merged.insert(0, json.dumps({"_schema": schema_obj}, ensure_ascii=False))
    try:
        _journal_append_lines(path, merged)
    except Exception as e:
        st["fail"] += 1
        st["pending"].extend(new_lines)
        del st["pending"][:-JOURNAL_PENDING_MAX]      # ⭐ v5.30: 종전 50줄 상한은 저장이 길게 막히면 표본을 버렸다
        _spill_write(label, path, st["pending"])
        if st["fail"] in (1, 3) or st["fail"] % 12 == 0:      # ⭐ v5.30: 장애가 길어져도 로그가 쏟아지지 않게 간헐 기록
            (logger.error if st["fail"] >= 3 else logger.warning)(
                f"[{label}] 저널 저장 실패 {st['fail']}회 연속 - 대기 {len(st['pending'])}줄 (메모리엔 보관, 5초 간격 재시도): {e}")
        return False
    st["pending"].clear()
    st["fail"] = 0
    try:
        sp = _spill_path(label)
        if os.path.exists(sp):
            os.remove(sp)
    except Exception as _e:
        logging.getLogger("main").debug(f"[무시된 예외] {_e!r}")
    return True


# ═══════════════════════════════════════════════════════════════════════════
# ⭐ v5.30 신규: 수집/저장/하우스키핑 스레드 분리 + 메모리 우선 비동기 저장
#   (설명은 파일 맨 위 [v5.30] 참조. 아래 스위치를 False 로 두면 해당 부분이 v5.29 동작으로 돌아간다)
# ═══════════════════════════════════════════════════════════════════════════
COLLECTOR_THREAD_ENABLED = True          # 표본 수집(1분/5분/분봉)을 별도 스레드로. False=매매 루프에서 순차 실행(v5.29)
COLLECTOR_SLOW_SEPARATE_THREAD = True    # 5분 표본/분봉 누적을 1분 표본 스레드와 분리(5분 표본이 길어져도 1분 표본이 안 늦어짐)
COLLECTOR_TICK_SEC = 0.5                 # 1분 표본 스레드 폴링 주기(종전 2초)
COLLECTOR_SLOW_TICK_SEC = 1.0
HOUSEKEEPING_THREAD_ENABLED = True       # 대시보드/하트비트/수동조회/최적화 폴링을 별도 스레드로
JOURNAL_WRITER_ENABLED = True            # 표본 파일 저장(fsync)을 저장 전용 스레드로. False=수집 스레드에서 동기 저장(v5.29)
MAIN_TICK_SEC = 1.0                      # 매매 루프 주기(종전 안쪽 2초/바깥 20초)
# ⭐ 2026-11-01 신규: 주문 지연 진단. 매매 단계(전략)는 한 스레드에서 순서대로 실행되고 주문은 체결 확인까지 기다리므로,
#   같은 평가 시각(09:50/10:50 등 정시)에 여러 전략이 동시에 진입/전환하면 뒤쪽 전략의 주문이 밀린다. 각 전략의 평가는 평가 시각 + SLOT_LAG_SEC(+60초)를
#   넘기면 "건너뜀(missed)" 처리되므로, 한 틱의 단계 합계가 길어지면 알려 준다(동작은 바꾸지 않는다).
STEP_SLOW_WARN_SEC = 8.0                 # 단계 1개가 이 초 이상 걸리면 로그(어느 전략이 오래 잡는지)
STEP_TOTAL_WARN_SEC = 30.0               # 한 틱의 단계 합계가 이 초 이상이면 로그(뒤쪽 전략 주문 지연)
STEP_TOTAL_ALERT_SEC = 90.0              # 이 초 이상이면 알림(평가 시각 지연 허용 120~180초에 근접 - 일부 전략 평가가 건너뛰어질 수 있음)
FINAL_LIQ_RETRY_SEC = 5.0                # 15:25 청산이 아직 완료 안 됐을 때 재시도 간격
FINAL_LIQ_DONE_POLL_SEC = 20.0           # 청산 완료 후 가상청산/요약 갱신 주기(종전 바깥 루프 주기)
LEDGER_RESET_POLL_SEC = 4.0              # 대시보드 원장 리셋 요청 폴링 간격(원장을 바꾸므로 매매 스레드에서 처리)
JOURNAL_PENDING_MAX = 5000               # 저장 실패 시 메모리/스필에 보관하는 최대 줄 수(종전 50)
JW_IDLE_SEC = 2.0
JW_RETRY_SEC = 5.0                       # 저장 실패 대기 줄 재시도 간격
WATCHDOG_THREAD_ENABLED = True          # v5.32: 스레드 감시/저장 정지 스필을 전용 스레드로(매매 스레드가 체결 대기에 묶여도 감시 지속). False=매매 루프에서 호출(v5.31)
WATCHDOG_TICK_SEC = 5.0
JW_STALL_SPILL_SEC = 20.0                # v5.31: journal-writer 가 한 작업에 이 초 넘게 묶이면 큐의 저널 줄을 스필 파일로 내린다
SIM_FAIL_RETRY_SEC = 5.0                 # 투자주체 조회 실패 뒤 1분 표본 재시도까지 대기(종전 10초)
SIM_ERR_COOLDOWN_SEC = 10.0              # 표본 수집 예외 뒤 재시도 쿨다운(종전 20초)
SIM_ANCHOR_TOL_SEC = 5.0                 # 앵커 간격에서 이만큼 이내로 늦은 표본은 원래 분 칸에 붙인다(그 이상 늦으면 지금 시각을 새 기준으로)
BG_STALL_WARN_SEC = 120                  # 1분 표본 스레드가 이 초 넘게 응답 없으면 경고(장중)
BG_STALL_WARN_SLOW_SEC = 420             # 5분 표본/분봉 스레드(분봉 수집은 오래 걸릴 수 있음)
BG_SUPERVISE_SEC = 10.0
HK_HEARTBEAT_INTERVAL_SEC = 1800         # (종전 main() 지역 상수) 잔고 포함 하트비트
HK_DASHBOARD_UPDATE_INTERVAL_SEC = 90    # 하트비트 사이 대시보드 갱신 주기
HK_LOG_HEARTBEAT_INTERVAL_SEC = 240      # watchdog STALE_THRESHOLD_SEC(600초)보다 충분히 짧게(API 호출 없는 로그 하트비트)

_jw = {"q": None, "q2": None, "thread": None, "thread2": None, "lock": threading.Lock(), "snap": {}, "states": {},
       "beat": time.time(), "cur": None, "stall_warned": 0.0}      # v5.31: q=저널 전용, q2=스냅샷/정리 전용
_jw_commit_lock = threading.Lock()      # v5.32: _journal_commit 직렬화(저장 스레드/유휴 재시도/종료 flush)
_JW_T_RE = re.compile(r'^\{"t": "([^"]*)"')


def _atomic_write_text(path: str, text: str, fsync: bool = True) -> None:
    """문자열을 임시파일+os.replace 로 원자적으로 저장(_atomic_write_json 과 같은 방식)."""
    dir_ = os.path.dirname(path) or "."
    fd, tmp_path = tempfile.mkstemp(dir=dir_, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            if fsync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _jw_ensure() -> None:
    with _jw["lock"]:
        if _jw["q"] is None:
            _jw["q"] = queue.Queue()
        if _jw["q2"] is None:
            _jw["q2"] = queue.Queue()
        th = _jw["thread"]
        if th is None or not th.is_alive():
            _jw["beat"] = time.time()
            th = threading.Thread(target=_jw_loop, args=(_jw["q"], True), name="journal-writer", daemon=True)
            _jw["thread"] = th
            th.start()
        th2 = _jw["thread2"]
        if th2 is None or not th2.is_alive():
            th2 = threading.Thread(target=_jw_loop, args=(_jw["q2"], False), name="snapshot-writer", daemon=True)
            _jw["thread2"] = th2
            th2.start()


def _jw_do_journal(path, lines, schema_obj, st, label, existing_ts) -> None:
    try:
        with _jw_commit_lock:
            _journal_commit(path, lines, schema_obj, st, label, existing_ts)   # 실패하면 내부에서 st["pending"]/스필에 보관
    except Exception as e:
        # _journal_commit 자체가 예상 밖 예외를 내도 줄을 잃지 않게 대기열에 되돌린다
        st["pending"].extend(lines)
        del st["pending"][:-JOURNAL_PENDING_MAX]
        st["fail"] = st.get("fail", 0) + 1
        logger.error(f"[{label}] 저널 처리 예외 - {len(lines)}줄을 대기열에 보관(5초 간격 재시도): {e}")


def _jw_do_snap(key) -> None:
    with _jw["lock"]:
        item = _jw["snap"].pop(key, None)
    if not item:
        return
    path, text = item
    last = None
    for _ in range(2):
        try:
            _atomic_write_text(path, text, fsync=True)
            return
        except Exception as e:
            last = e
            time.sleep(0.3)
    logger.warning(f"[저장스레드] 스냅샷({os.path.basename(path)}) 저장 실패(저널은 정상): {last}")


def _jw_retry_pending() -> None:
    """유휴 시: 저장 실패로 대기 중인 줄이 있으면 새 표본이 없어도 JW_RETRY_SEC 마다 다시 쓴다(장 마감 직전 실패분이 영영 안 써지는 것 방지)."""
    for st in list(_jw["states"].values()):
        try:
            if st.get("pending") and time.time() - st.get("last_try", 0.0) >= JW_RETRY_SEC and st.get("path"):
                with _jw_commit_lock:
                    _journal_commit(st["path"], [], st.get("schema"), st, st.get("label", "저널"), set())
        except Exception as e:
            logger.debug(f"[저장스레드] 대기 줄 재시도 예외(무시): {e}")


def _jw_loop(q, is_journal: bool = True) -> None:
    """is_journal=True: 저널 줄 저장 + 대기 줄 재시도 전용(가장 중요, 짧은 작업만). False: 스냅샷(.json)/정리 같은 무거운 작업 전용."""
    while True:
        try:
            job = q.get(timeout=JW_IDLE_SEC)
        except queue.Empty:
            job = None
        if is_journal:
            _jw["cur"] = job
            _jw["beat"] = time.time()
        try:
            if job is None:
                if is_journal:
                    _jw_retry_pending()
            elif job[0] == "journal":
                _jw_do_journal(*job[1:])
            elif job[0] == "snap":
                _jw_do_snap(job[1])
            elif job[0] == "call":
                job[1](*job[2])
        except Exception as e:
            logger.error(f"[저장스레드] '{job[0] if job else 'idle'}' 처리 예외(계속): {e}")
        finally:
            if is_journal:
                _jw["cur"] = None
                _jw["beat"] = time.time()
            if job is not None:
                q.task_done()


def _jw_spill_backlog() -> int:
    """⭐ v5.31: journal-writer 가 정지했을 때, 처리 중이거나 큐에 쌓인 저널 줄을 스필 파일(임시폴더, 다른 파일시스템)에 즉시 내린다.
    재시작하면 _journal_commit 의 스필 복구가 같은 경로의 줄을 이어 쓴다(같은 t 의 중복은 읽을 때 합쳐짐). 내린 줄 수를 돌려준다."""
    q = _jw.get("q")
    jobs = []
    cur = _jw.get("cur")
    if cur and cur[0] == "journal":
        jobs.append(cur)
    if q is not None:
        with q.mutex:
            jobs += [j for j in list(q.queue) if j and j[0] == "journal"]
    groups = {}
    for j in jobs:
        _k, path, lines, _schema, st, label, _ex = j
        g = groups.setdefault((label, path), {"st": st, "lines": []})
        g["lines"].extend(lines)
    n = 0
    for (label, path), g in groups.items():
        seen, out = set(), []
        for ln in list(g["st"].get("pending") or []) + g["lines"]:
            if ln in seen:
                continue
            seen.add(ln)
            out.append(ln)
        out = out[-JOURNAL_PENDING_MAX:]
        if _spill_write(label, path, out):
            n += len(out)
    return n


def _jw_check_stall() -> None:
    """journal-writer 가 JW_STALL_SPILL_SEC 넘게 한 작업(예: fsync)에 묶여 있으면 큐의 줄을 스필로 내리고 알린다(5분에 1회 알림, 1분에 1회 스필 갱신)."""
    q = _jw.get("q")
    if q is None:
        return
    now_t = time.time()
    busy = _jw.get("cur") is not None or q.unfinished_tasks > 0
    if busy and now_t - _jw.get("beat", now_t) > JW_STALL_SPILL_SEC:
        # v5.32: 스필은 감시 주기(WATCHDOG_TICK_SEC)마다 갱신(정지 중 새로 쌓인 줄 포함), 로그/알림만 간헐적으로
        if now_t - _jw.get("spill_ts", 0.0) >= WATCHDOG_TICK_SEC:
            _jw["spill_ts"] = now_t
            n = _jw_spill_backlog()
            if now_t - _jw.get("stall_warned", 0.0) > 60:
                _jw["stall_warned"] = now_t
                logger.error(f"[저장스레드] journal-writer 가 {int(now_t - _jw['beat'])}초째 응답 없음(디스크 정지 의심) - 대기 저널 {n}줄을 스필 파일로 보관")
                if now_t - _jw.get("stall_alert_ts", 0.0) > 300:
                    _jw["stall_alert_ts"] = now_t
                    _bg_alert_async("error", f"표본 저장 스레드 {int(now_t - _jw['beat'])}초째 정지(디스크 fsync 의심) - 대기 {n}줄 임시 보관")


def _journal_enqueue(path: str, lines: list, schema_obj, st: dict, label: str, existing_ts: set) -> bool:
    """저널 줄 저장을 저장 스레드에 맡긴다(호출 스레드는 디스크를 기다리지 않는다). 비활성이면 종전처럼 동기 저장."""
    st["path"], st["label"], st["schema"] = path, label, schema_obj
    if not JOURNAL_WRITER_ENABLED:
        return _journal_commit(path, lines, schema_obj, st, label, existing_ts)
    _jw_ensure()
    _jw["states"][label] = st
    _jw["q"].put(("journal", path, lines, schema_obj, st, label, existing_ts))
    return True


def _snapshot_enqueue(key: str, path: str, text: str) -> None:
    """스냅샷(.json) 저장. 직렬화(text)는 호출 스레드에서 끝내고 쓰기만 저장 스레드가 한다. 밀리면 최신 1개로 합친다."""
    if not JOURNAL_WRITER_ENABLED:
        try:
            _atomic_write_text(path, text, fsync=True)
        except Exception as e:
            logger.warning(f"[유사도] 스냅샷({os.path.basename(path)}) 저장 실패(저널은 정상): {e}")
        return
    _jw_ensure()
    with _jw["lock"]:
        is_new = key not in _jw["snap"]
        _jw["snap"][key] = (path, text)
    if is_new:
        _jw["q2"].put(("snap", key))


def _jw_call(fn, *args) -> None:
    """무거운 일회성 작업(예: 지난 파일 압축 정리)을 저장 스레드에서 실행."""
    if not JOURNAL_WRITER_ENABLED:
        fn(*args)
        return
    _jw_ensure()
    _jw["q2"].put(("call", fn, args))


def _jw_flush(timeout: float = 5.0) -> None:
    """종료 직전(atexit): 큐에 남은 저장을 마저 처리하고 대기 줄을 1회 더 시도한다."""
    qs = [x for x in (_jw.get("q"), _jw.get("q2")) if x is not None]
    if not qs:
        return
    end = time.time() + timeout
    while any(q.unfinished_tasks for q in qs) and time.time() < end:
        time.sleep(0.05)
    got = _jw_commit_lock.acquire(timeout=max(0.5, timeout / 2))      # v5.32: 저장 스레드가 멈춰 락을 쥐고 있으면 건너뛰고(아래에서 스필) 종료가 막히지 않게
    if got:
        try:
            for st in list(_jw["states"].values()):
                try:
                    if st.get("pending") and st.get("path"):
                        _journal_commit(st["path"], [], st.get("schema"), st, st.get("label", "저널"), set())
                except Exception:
                    pass
        finally:
            _jw_commit_lock.release()
    try:                       # 시간 안에 못 비운 저널 줄은 스필로 남겨 다음 기동 때 복구
        if qs[0].unfinished_tasks:
            _jw_spill_backlog()
    except Exception:
        pass


atexit.register(_jw_flush)


# ── 오늘 1분 표본 이력 메모리 캐시 ───────────────────────────────────────────────
# 수집 스레드가 유일한 쓰기 주체이고, 매매/대시보드 스레드는 복사본(view)만 읽는다.
_sim_cache_lock = threading.RLock()
_sim_cache = {"date": None, "doc": None}


def _sim_doc_view(doc: dict) -> dict:
    v = {k: doc[k] for k in doc if k not in ("points", "meta")}
    v["points"] = list(doc.get("points") or [])
    if "meta" in doc:
        v["meta"] = copy.deepcopy(doc["meta"])
    return v


def _sim_cache_doc(today_str: str) -> dict:
    """오늘 이력 문서(살아 있는 객체). 처음 한 번만 디스크(저널/스냅샷)에서 복원한다. 호출 측이 _sim_cache_lock 을 잡고 변경할 것."""
    with _sim_cache_lock:
        if _sim_cache["date"] == today_str and _sim_cache["doc"] is not None:
            return _sim_cache["doc"]
        doc = _load_similarity_history_disk(today_str)
        _sim_cache["date"] = today_str
        _sim_cache["doc"] = doc
        return doc


# ── 5분 표본 이력 메모리 캐시(종전: 5분마다 저널 전체 재읽기) ───────────────────────
_slow_cache_lock = threading.Lock()
_slow_cache = {"date": None, "doc": None}


def _slow_cache_doc(today_str: str, path: str, jpath: str, now: datetime) -> dict:
    with _slow_cache_lock:
        if _slow_cache["date"] == today_str and _slow_cache["doc"] is not None:
            return _slow_cache["doc"]
        doc = None
        try:
            doc = _read_similarity_journal(jpath, today_str)
        except Exception as e:
            logger.warning(f"[5분표본] 저널 읽기 실패(스냅샷으로 대체): {e}")
        if doc is None and os.path.exists(path):   # .json만 있는 날(장중 배포): 저널로 이어 쓴다
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if raw.get("date") == today_str and isinstance(raw.get("points"), list):
                    doc = raw
                    _journal_enqueue(jpath, [json.dumps(x, ensure_ascii=False) for x in raw["points"]],      # v5.32: 저장 스레드로(fsync 정지에 수집 스레드가 묶이지 않게)
                                     SLOW_SAMPLES_SCHEMA, _slow_jstate, "5분표본", set())
            except Exception as e:      # 손상 파일은 덮어쓰기 전에 백업(1분 표본 이력과 동일 정책)
                logger.warning(f"[5분표본] 기존 파일 읽기 실패 - 백업 후 새로 시작: {e}")
                try:
                    os.replace(path, path + ".corrupt-" + now.strftime("%Y%m%d-%H%M%S"))
                except Exception:
                    pass
        if doc is None:
            doc = {"date": today_str, "points": []}
        _slow_cache["date"] = today_str
        _slow_cache["doc"] = doc
        return doc


def _sim_due_anchor(now_ts: float) -> float:
    """⭐ v5.30: 1분 표본의 \"기준 시각\". 직전 기준+간격이 지났으면 그 칸(드리프트 없음)에 붙이고, 너무 늦었으면(SIM_ANCHOR_TOL_SEC 초과 또는
    직전 기준이 없거나 2칸 이상 비었으면) 지금을 새 기준으로 삼는다(몰아서 연속 수집하는 폭주 방지)."""
    prev = _last_similarity_sample_ts
    iv = SIMILARITY_SAMPLE_INTERVAL_SEC
    if prev <= 0 or now_ts - prev >= 2 * iv:
        return now_ts
    nxt = prev + iv
    return nxt if (now_ts - nxt) < SIM_ANCHOR_TOL_SEC else now_ts


def _similarity_journal_path(date_str: str) -> str:
    return _similarity_history_path(date_str)[:-len(".json")] + ".jsonl"


def _read_similarity_journal(path: str, today_str: str) -> Optional[dict]:
    """저널을 읽어 {"date","points","meta"}로 돌려준다. 파일이 없으면 None. 깨진 줄은 건너뛴다."""
    if not os.path.exists(path):
        return None
    points, meta, bad = [], None, 0
    _tidx, _dups = {}, 0      # ⭐ v5.30: 같은 t 의 중복 줄(부분 기록 뒤 재시도 등)은 마지막 줄로 합친다
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if not isinstance(rec, dict):
                bad += 1
                continue
            if "_meta" in rec:
                if isinstance(rec["_meta"], dict):
                    meta = rec["_meta"]
            elif "_schema" in rec:
                continue
            elif "t" in rec:
                _tk = str(rec.get("t"))
                if _tk in _tidx:
                    points[_tidx[_tk]] = rec
                    _dups += 1
                else:
                    _tidx[_tk] = len(points)
                    points.append(rec)
    if _dups:
        logger.debug(f"[유사도] 저널 {os.path.basename(path)}: 같은 시각 중복 줄 {_dups}개 합침")
    if bad:   # 깨진 줄은 파일에 그대로 남으므로 같은 줄 수에 대해선 한 번만 경고(매 분 반복 방지)
        if _journal_bad_seen.get(path) != bad:
            _journal_bad_seen[path] = bad
            logger.warning(f"[유사도] 저널 {os.path.basename(path)}: 깨진 줄 {bad}개 건너뜀")
    doc = {"date": today_str, "points": points}
    if meta is not None:
        doc["meta"] = meta
    return doc


def _journal_append_lines(path: str, lines: list) -> None:
    """저널 끝에 줄을 추가(flush+fsync). 직전에 잘린 줄이 있어 끝이 개행이 아니면 먼저 개행을 넣어 줄이 붙지 않게 한다."""
    need_nl = False
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as f:
            f.seek(-1, os.SEEK_END)
            need_nl = f.read(1) != b"\n"
    with open(path, "a", encoding="utf-8") as f:
        if need_nl:
            f.write("\n")
        for ln in lines:
            f.write(ln + "\n")
        f.flush()
        os.fsync(f.fileno())


def _migrate_legacy_similarity_history() -> None:
    """구버전 단일 파일(intraday_similarity_history.json)이 남아 있으면, 그 안의 날짜(date)
    기준 일자별 파일로 옮기고 구버전 파일을 지운다(프로세스당 최초 1회만 시도). 이미 같은
    날짜의 일자별 파일이 있으면 그것을 덮어쓰지 않는다. 읽기 실패 시 구버전 파일은 건드리지
    않고 넘어간다."""
    global _sim_legacy_migrated
    if _sim_legacy_migrated:
        return
    _sim_legacy_migrated = True
    try:
        if not os.path.exists(INTRADAY_SIMILARITY_HISTORY_LEGACY_FILE):
            return
        with open(INTRADAY_SIMILARITY_HISTORY_LEGACY_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        d = raw.get("date")
        pts = raw.get("points")
        datetime.strptime(d, "%Y-%m-%d")  # 형식 검증(잘못되면 예외 → 아래에서 무시)
        if not isinstance(pts, list):
            raise ValueError("points가 리스트가 아님")
        target = _similarity_history_path(d)
        if not os.path.exists(target):
            _atomic_write_json(target, {"date": d, "points": pts}, ensure_ascii=False)
        os.remove(INTRADAY_SIMILARITY_HISTORY_LEGACY_FILE)
        logger.info(f"[유사도] 구버전 표본 이력을 일자별 파일로 이전: {os.path.basename(target)}")
    except Exception as e:
        logger.warning(f"[유사도] 구버전 표본 이력 이전 실패 (구버전 파일은 그대로 둠): {e}")


def _cleanup_old_similarity_history(today_d: date) -> None:
    """하루 한 번 실행하는 저장 정리.
    (1) 지난 날짜의 .jsonl 저널은 같은 날짜 .json 스냅샷이 완전하면(점 개수 일치) .jsonl.gz로 압축하고 원본 삭제(1분/5분 표본).
        스냅샷이 없거나 덜 찼으면 건드리지 않는다. 지난 날짜는 .json을 읽으면 되므로 읽기 쪽은 영향 없음.
    (2) SIMILARITY_HISTORY_KEEP_DAYS>0이면 그보다 오래된 파일을 모든 일자별 저장물(1분/5분 표본, 분봉, 체결로그)에서 삭제.
        0이면 삭제 안 함(전부 보관)."""
    import gzip
    base_dir = DAY_DIR
    today_s = today_d.isoformat()
    try:   # (1) 압축
        for prefix in (INTRADAY_SIMILARITY_HISTORY_PREFIX, SLOW_SAMPLES_PREFIX):
            for name in os.listdir(base_dir):
                if not (name.startswith(prefix) and name.endswith(".jsonl")):
                    continue
                ds = name[len(prefix):-len(".jsonl")]
                if len(ds) != 10 or ds >= today_s:
                    continue
                jp, sp = os.path.join(base_dir, name), os.path.join(base_dir, f"{prefix}{ds}.json")
                try:
                    if not os.path.exists(sp):
                        continue
                    jdoc = _read_similarity_journal(jp, ds)
                    with open(sp, "r", encoding="utf-8") as f:
                        sdoc = json.load(f)
                    jn, sn = len((jdoc or {}).get("points") or []), len(sdoc.get("points") or [])
                    if jn == 0 or sn < min(jn, SIMILARITY_HISTORY_MAX_POINTS):
                        logger.info(f"[저장정리] {name} 압축 보류(스냅샷 {sn}점 < 저널 {jn}점)")
                        continue
                    _gz_tmp = jp + ".gz.tmp"
                    with open(jp, "rb") as fi, gzip.open(_gz_tmp, "wb") as fo:
                        raw_bytes = fi.read()
                        fo.write(raw_bytes)
                    with gzip.open(_gz_tmp, "rb") as _chk:   # 검증 후에만 확정/원본 삭제
                        if _chk.read() != raw_bytes:
                            os.remove(_gz_tmp)
                            raise IOError("gz 검증 불일치")
                    os.replace(_gz_tmp, jp + ".gz")
                    os.remove(jp)
                    logger.info(f"[저장정리] {name} -> .gz 압축({jn}점)")
                except Exception as e:
                    logger.warning(f"[저장정리] {name} 압축 실패(무시): {e}")
    except Exception as e:
        logger.warning(f"[저장정리] 압축 단계 실패(무시): {e}")
    if SIMILARITY_HISTORY_KEEP_DAYS <= 0:
        return
    try:   # (2) 보관기간 삭제 - 모든 일자별 저장물
        cutoff = today_d - timedelta(days=SIMILARITY_HISTORY_KEEP_DAYS)
        prefixes = (INTRADAY_SIMILARITY_HISTORY_PREFIX, SLOW_SAMPLES_PREFIX, MINUTE_BARS_PREFIX, TRADE_EXEC_LOG_PREFIX)
        for name in os.listdir(base_dir):
            pre = next((x for x in prefixes if name.startswith(x)), None)
            if pre is None or not name.endswith((".json", ".jsonl", ".jsonl.gz")):
                continue
            ds = name[len(pre):len(pre) + 10]
            try:
                d = datetime.strptime(ds, "%Y-%m-%d").date()
            except ValueError:
                continue
            if d < cutoff:
                os.remove(os.path.join(base_dir, name))
                logger.info(f"[저장정리] 보관기간({SIMILARITY_HISTORY_KEEP_DAYS}일) 지난 파일 삭제: {name}")
    except Exception as e:
        logger.warning(f"[저장정리] 오래된 파일 삭제 실패 (무시): {e}")


def _load_similarity_history(today_str: str) -> dict:
    """⭐ v5.30: 오늘 1분 표본 이력을 메모리 캐시에서 돌려준다(복사본 - 호출 측이 points 를 바꿔도 캐시는 안전).
    종전엔 호출마다 JSONL 전체를 다시 읽고 파싱했다(B8b/A10b/S4/유사도/대시보드가 모두). 오늘이 아닌 날짜는 캐시하지 않고 디스크에서 읽는다."""
    if today_str != datetime.now(KST).date().isoformat():
        return _load_similarity_history_disk(today_str)
    with _sim_cache_lock:
        return _sim_doc_view(_sim_cache_doc(today_str))


def _load_similarity_history_disk(today_str: str) -> dict:
    _migrate_legacy_similarity_history()
    jpath = _similarity_journal_path(today_str)
    try:
        doc = _read_similarity_journal(jpath, today_str)
        if doc is not None:
            doc["points"] = doc["points"][-SIMILARITY_HISTORY_MAX_POINTS:]
            return doc
    except Exception as e:
        logger.warning(f"[유사도] 저널 읽기 실패 (스냅샷으로 대체 시도): {e}")
    path = _similarity_history_path(today_str)
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("points"), list):
                # 장중 배포 등으로 .json만 있는 날: 저널을 만들어 이어 쓴다(이미 저널이 있으면 건드리지 않음)
                if not os.path.exists(jpath):
                    try:
                        _lines = []
                        if raw.get("meta"):
                            _lines.append(json.dumps({"_meta": raw["meta"]}, ensure_ascii=False))
                        _lines += [json.dumps(pt, ensure_ascii=False) for pt in raw["points"]]
                        _journal_append_lines(jpath, _lines)
                        logger.info(f"[유사도] 기존 .json({len(raw['points'])}점)으로 저널 생성: {os.path.basename(jpath)}")
                    except Exception as e:
                        logger.warning(f"[유사도] 저널 생성 실패(스냅샷만 사용): {e}")
                return raw
    except Exception as e:
        logger.warning(f"[유사도] 표본 이력 복원 실패 (빈 이력으로 시작): {e}")
        # ⭐ 2026-10-14: 손상 파일을 그대로 두면 다음 저장이 빈 이력으로 덮어써 하루치가 사라진다 -> 먼저 백업
        try:
            _bak = path + ".corrupt-" + datetime.now(KST).strftime("%Y%m%d-%H%M%S")
            os.replace(path, _bak)
            logger.warning(f"[유사도] 손상 파일 백업: {_bak}")
        except Exception:
            pass
    return {"date": today_str, "points": []}


# ⭐ 2026-10-10 신규: 시초 미갱신 가드. 장 시작 직후 첫 점들의 지수/KODEX200/인버스 가격이 '전일 마지막 값 그대로'인 날이
# 많아(백테스트 8일 중 6일), 그 값이 체결가로 쓰이면 시초 구간 결과가 가짜가 된다. 09:10 전에 한해 가격이 전일 마지막 값과
# 달라지기 전까지는 ETF 가격을 None으로 저장하고(stale_k200/stale_inv=True), 지수는 값을 남기되 stale_idx=True만 붙인다.
# (백테스트 엔진은 None을 읽어 첫 유효 가격으로 채움. 09:10 이후엔 개입하지 않으므로 진짜로 안 움직인 날도 안전)
SIM_OPEN_GUARD_END = "09:10:00"
SIM_GAP_WARN_SEC = 120
SIM_OPEN_WARMUP_SEC = 30     # ⭐ 2026-10-14: 개장 후 이 초 이내 표본 = warm(전일값 혼입). 10-13 09:00:01 표본에서 idx/nav/basis/선물누적이 전일값이었는데
                             #   idx는 전일 마지막 표본과 값이 달라(공식 종가 != 마지막 표본) stale_idx가 안 붙어 B8b/A10b 리베이스 기준점이 오염됐다.
SIM_CUM_KEYS = ("fut_frgn", "fut_orgn", "fut_frgn_b", "fut_frgn_s", "fut_orgn_b", "fut_orgn_s", "prog_nonarb", "prog_arb")
SIM_FLOW_FREEZE_FROM = "15:20:00"   # 이후 투자주체 값이 안 바뀌면 flow_frozen
SIM_IDX200_CODE = "2001"   # ⭐ 2026-10-11: KOSPI200 지수(기존 idx는 INTRADAY_INDEX_CODE="0001" 코스피 종합이라 별도 필드 idx200으로 병행 저장)
# ⭐ 2026-10-14 신규: 1분 표본 A계층(선물 호가/투자자 매수·매도 분리/차익 프로그램) 부하 보호.
# 표본 시작 후 이 시간(초)이 이미 지났으면 신규 추가 항목(선물 호가·차익)은 건너뛴다 -> 핵심 필드(투자주체/idx/ETF) 공백 방지.
SIM_TIER_A_BUDGET_SEC = 7.0
# ⭐ 2026-10-15: 선물 호가 전용 예산. 선물 호가를 ETF 직후로 앞당겼으므로 경과가 길 때만 건너뛴다(10-15: 12/384표본 skip 원인 대응).
SIM_FUT_OB_BUDGET_SEC = 12.0
# ⭐ 2026-10-20 신규: 일시적 조회 실패로 표본이 비는 것을 줄인다(10-20: 384표본 중 94표본에 err, 대부분 1~2표본짜리 끊김).
#   1) 실패한 항목만 즉시 1회 재시도(표본 시작 후 SIM_RETRY_BUDGET_SEC 이내일 때만 -> lat 폭증/1분 주기 지연 방지)
#   2) 그래도 실패하면 직전 "실측" 값으로 채우되(SIM_FILL_MAX_AGE_SEC 이내) 표본에 filled="필드:방법,..." 로 표시.
#      방법: ffill=직전 실측값 / mid=인버스 호가 중간값 / calc=fut_px-idx200. 보간(미래값 사용)은 하지 않는다.
#      15:20 이후(마감 구간 동결)는 채우지 않는다(cum_frozen/flow_frozen 판정 오염 방지).
SIM_RETRY_ENABLED = True
SIM_RETRY_BUDGET_SEC = 40.0
SIM_RETRY_GAP_SEC = 0.4
SIM_FILL_ENABLED = True
SIM_FILL_MAX_AGE_SEC = 130
SIM_FILL_GROUPS = {   # err 키 -> 그 실패로 비게 되는 필드
    "fut_inv": ["fut_frgn", "fut_orgn", "fut_prsn", "fut_frgn_b", "fut_frgn_s", "fut_orgn_b", "fut_orgn_s"],
    "prog": ["prog_nonarb", "prog_arb"],
    "fut_q": ["fut_px", "fut_vol", "fut_oi"],
    "fut_ob": ["fut_a1", "fut_b1", "fut_aq1", "fut_bq1"],
    "inv_px": ["inv", "inv_vol"],
}
_SIM_GUARD_KEYS = ("idx", "idx200", "k200", "inv")
# ⭐ 2026-11-19 신규: 시초 지수 '전일 종가 계열' 표본 가드(비율 기준). 갭이 큰 날(11-06: 갭 -9%) 09:00 첫 표본만이 아니라 09:01~09:02 에도
#   지수가 전일 종가 계열 값으로 남아(ETF 는 이미 갭 반영) xlsx 지수 열로 계산한 시가->종가가 틀어졌다(11-06 -6.2% vs 실제 시가 대비 +2.8%).
#   open0/warm 가드는 시가=0 응답·개장 후 30초만 잡으므로, 개장 후 SIM_RATIO_GUARD_END 전까지 '지수/KODEX200 비율'이 전일 마지막 비율에서
#   SIM_RATIO_TOL_* 넘게 벗어난 지수 표본에 stale_idx(또는 stale_idx200)+stale_ratio 를 붙인다(값은 지우지 않음, 리포트 stale_idx 처리와 같음).
#   비율이 전일 비율 근처로 한 번 돌아오면 그 지수는 이후 판정하지 않는다(진짜 괴리를 계속 stale 로 덮지 않게).
SIM_RATIO_GUARD_ENABLED = True
SIM_RATIO_GUARD_END = "09:15:00"
SIM_RATIO_TOL = {"idx": 0.02, "idx200": 0.01}
_sim_ratio = {"date": None, "ref": {}, "ok": {}}
# ⭐ 2026-10-11: 일자 파일 상단 "schema"에 기록되는 필드 설명(단위/누적 여부/수집시각 의미). 해석 혼선 방지용.
SIM_SCHEMA = {
    "t": "표본 수집 시작 시점의 로컬 KST 시각(HH:MM:SS). 거래소 체결시각이 아님(기존과 동일)",
    "lat": "한 표본 전체 API 수집 소요(초). 실제 각 값의 시점은 t ~ t+lat",
    "prsn/frgn/orgn": "코스피 투자주체 누적 순매수(원, 당일 누적)",
    "idx": "코스피 종합(0001) 지수 포인트 - 순간값",
    "idx200": "KOSPI200(2001) 지수 포인트 - 순간값",
    "k200/inv": "KODEX200(069500)/인버스(114800) 현재가(원) - 순간값",
    "fut_frgn/fut_orgn": "선물 외국인/기관 순매수(kis_client_v2 반환 단위 그대로, 당일 누적)",
    "prog_nonarb": "비차익 프로그램 순매수(kis_client_v2 반환 단위 그대로, 당일 누적)",
    "basis": "선물 베이시스(포인트) - 순간값",
    "fut_px/fut_vol/fut_oi": "미니KOSPI200 선물 현재가(pt) - 순간값 / 누적거래량(계약, 당일 누적) / 미결제약정(계약) - 순간값",
    "{k200|inv}_a1/_b1": "매도1/매수1 호가(원) - 순간값",
    "{k200|inv}_aq1/_bq1": "매도1/매수1 잔량(주) - 순간값",
    "nav_{k200|inv}": "ETF iNAV(원) - 순간값",
    "dprt_{k200|inv}": "ETF 괴리율(%) - 순간값",
    "prog_arb": "차익 프로그램 순매수(kis_client_v2 반환 단위 그대로, 당일 누적). prog_nonarb와 함께 봐야 프로그램 해석이 완성됨 (2026-10-14 신규)",
    "fut_{frgn|orgn}_b/_s": "선물 외국인/기관 매수·매도 (kis_client_v2 반환 단위 그대로, 당일 누적). 순매수 변화가 매수 증가 때문인지 매도 감소 때문인지 구분용 (2026-10-14 신규)",
    "fut_a1/fut_b1": "미니선물 매도1/매수1 호가(pt) - 순간값 (2026-10-14 신규)",
    "fut_aq1/fut_bq1": "미니선물 매도1/매수1 잔량(계약) - 순간값. ETF 호가보다 선행 여부 확인용 (2026-10-14 신규)",
    "o_futob": "선물 호가 응답 도착 시각(표본 시작 후 경과초) (2026-10-14 신규)",
    "err 값 '*:skip'": "표본 수집이 SIM_TIER_A_BUDGET_SEC(선물 호가는 SIM_FUT_OB_BUDGET_SEC)를 넘겨 신규 항목을 건너뜀 (2026-10-14 신규)",
    "stale_*": "09:10 이전 전일값 그대로인 값에 붙는 플래그 (2026-10-14: 시초 warm 표본은 idx/idx200/k200/inv 전부 stale)",
    "stale_ratio": "지수(idx/idx200)가 전일 종가 계열로 의심돼 stale_idx(·stale_idx200)를 붙인 표본의 표시. 개장 후 SIM_RATIO_GUARD_END 전까지 지수/KODEX200 비율이 전일 마지막 비율에서 SIM_RATIO_TOL 넘게 벗어날 때(큰 갭일 09:01~09:02 등) (2026-11-19 신규)",
    "warm": "개장 직후 SIM_OPEN_WARMUP_SEC 이내 표본. 지수/NAV/베이시스/선물 누적 등 전일값이 섞일 수 있어 분석에서 제외 권장 (2026-10-14 신규)",
    "flow_frozen": "15:20 이후 투자주체(prsn/frgn/orgn) 값이 직전 표본과 같음 = KIS 마감 구간 미갱신 (2026-10-14 신규)",
    "gap_sec": "직전 표본과의 간격이 SIM_GAP_WARN_SEC 초과일 때 그 간격(초) (2026-10-14 신규)",
    "{k200|inv}_vol": "ETF 당일 누적거래량(주) - 현재가 응답의 acml_vol, 당일 누적 (2026-10-12 신규)",
    "o_{k200|inv}{px|ob}": "ETF 현재가/호가 응답이 도착한 시각(표본 시작 후 경과초). 현재가-호가 시점 차이 = ob - px (2026-10-12 신규)",
    "err": "이번 표본에서 조회 실패해 None이 된 항목명(쉼표 구분). 재시도/채움 뒤에도 실패 사실은 그대로 남는다. 없으면 키 자체가 없음 (2026-10-12 신규)",
    "filled": "err로 비게 된 값을 채웠다는 표시 '필드:방법,...'. 방법 ffill=직전 실측값(130초 이내), mid=인버스 호가 중간값, calc=fut_px-idx200(근사, 표본별 최대 약 0.7pt 차이). 보간 없음. 15:20 이후는 채우지 않음 (2026-10-20 신규)",
    "skip_n/skip_why": "직전 표본 이후 표본 전체를 건너뛴 횟수와 마지막 사유. 수집 공백 원인 추적용 (2026-10-12 신규)",
    "{idx|idx200|k200|inv}_h/_l": "당일 누적 고가/저가(지수 pt 또는 ETF 원) - 표본 시점까지의 값. 1분 내 극값 보완 (2026-10-14 신규)",
    "meta": "파일 상단 meta.open / meta.prev_close: 지수·ETF 당일 시가/전일종가(응답 필드에서 추출, 0 제외) (2026-10-14 신규)",
    "open0": "해당 표본 시점 시가가 0(=아직 체결 전)이라 값이 전일값. stale_* 판정의 근거 (2026-10-14 신규)",
    "cum_frozen": "15:20 이후 선물 투자자(순매수/매수/매도)·프로그램 누적값 중 값이 있는 항목이 전부 직전 표본과 같음 = 마감 구간 미갱신 (2026-10-14 신규)",
    "meta.fut_unit/fut_code": "선물 투자자 값의 단위(amt=대금, qty=수량)와 선물 종목코드. 하루 중 바뀌면 바뀐 표본에 fut_unit/fut_code 키가 직접 붙음 (2026-10-14 신규)",
    "저장 방식": "원본은 .jsonl 저널(한 줄=표본, {\"_meta\"}/{\"_schema\"} 줄 포함). .json은 N개마다 만드는 스냅샷이라 장중에는 최대 SIM_SNAPSHOT_EVERY개 뒤처질 수 있음 (2026-10-14 신규)",
    "save_fail_n": "직전 표본들의 저널 저장이 연속 실패했다가 복구된 횟수(재시도로 이번 표본에 함께 기록됨) (2026-10-14 신규)",
    "5분 표본 결합": "intraday_slow_samples_*.json(5분)은 1분 표본에 as-of 방식(해당 시각 이전 가장 최근 5분 점)으로 붙여 분석할 것. 5분 점의 warm/stale_*/deferred_n 참고 (2026-10-14 신규)",
    "fut_prsn": "선물 개인 순매수(클라이언트가 제공할 때만 저장, 당일 누적) (2026-10-12 신규)",
}
_sim_guard = {"date": None, "prev": None, "changed": {}}


def _sim_prev_day_last_point(today_str: str):
    """오늘보다 이전 가장 최근 일자 파일(.jsonl 우선, 없으면 .json)에서 idx/k200/inv 각각의 마지막 유효값을 읽는다(없으면 None)."""
    try:
        base = DAY_DIR; best = None
        for name in os.listdir(base):
            if name.startswith(INTRADAY_SIMILARITY_HISTORY_PREFIX) and name.endswith((".json", ".jsonl")):
                ds = name[len(INTRADAY_SIMILARITY_HISTORY_PREFIX):].rsplit(".json", 1)[0]
                if len(ds) == 10 and ds < today_str and (best is None or ds > best):
                    best = ds
        if not best:
            return None
        doc = _read_similarity_journal(_similarity_journal_path(best), best)
        if doc is not None:
            pts = doc.get("points") or []
        else:
            with open(_similarity_history_path(best), "r", encoding="utf-8") as f:
                pts = json.load(f).get("points") or []
        prev = {}
        for k in _SIM_GUARD_KEYS:
            for p in reversed(pts):
                if p.get(k) is not None:
                    prev[k] = float(p[k]); break
        return prev or None
    except Exception as e:
        logger.debug(f"[유사도] 전일 마지막 값 조회 실패(시초 가드 생략): {e}")
        return None


def _sim_apply_open_guard(today_str: str, t_str: str, point: dict, det: Optional[dict] = None) -> None:
    g = _sim_guard
    if g["date"] != today_str:
        g["date"] = today_str; g["prev"] = _sim_prev_day_last_point(today_str); g["changed"] = {k: False for k in _SIM_GUARD_KEYS}
    prev = g["prev"]
    # ⭐ 2026-10-14: 값 비교 대신 응답의 당일 시가=0 여부로 정확 판정(공식 종가 != 마지막 표본이라 값 비교가 빗나가던 문제)
    if det:
        for k in _SIM_GUARD_KEYS:
            if point.get(k) is not None and (det.get(k) or {}).get("open") == 0:
                point["stale_" + k] = True
                point["open0"] = True
                if k not in ("idx", "idx200"):
                    point[k] = None
    _open_t = _shift_hhmm("09:00", _open_shift_sec(today_str)) + ":00"
    if _open_t <= t_str and _secs(t_str) - _secs(_open_t) < SIM_OPEN_WARMUP_SEC:
        point["warm"] = True
        for k in _SIM_GUARD_KEYS:
            if point.get(k) is None:
                continue
            point["stale_" + k] = True
            if k not in ("idx", "idx200"):
                point[k] = None
        return
    guard_end = _shift_hhmm(SIM_OPEN_GUARD_END[:5], _open_shift_sec(today_str)) + ":00"
    if not prev or t_str >= guard_end:
        return
    for k in _SIM_GUARD_KEYS:
        v = point.get(k)
        if v is None or g["changed"].get(k):
            continue
        pv = prev.get(k)
        if pv is not None and abs(float(v) - pv) < 1e-9:
            point["stale_" + k] = True
            if k not in ("idx", "idx200"):
                point[k] = None
        else:
            g["changed"][k] = True


def _sim_apply_ratio_guard(today_str: str, t_str: str, point: dict) -> None:
    """시초 지수 표본이 전일 종가 계열인지 지수/KODEX200 비율로 판정해 stale_idx(·stale_idx200)+stale_ratio 를 붙인다. 값은 지우지 않는다."""
    if not SIM_RATIO_GUARD_ENABLED:
        return
    g = _sim_ratio
    if g["date"] != today_str:
        prev = (_sim_guard.get("prev") if _sim_guard.get("date") == today_str else None) or _sim_prev_day_last_point(today_str) or {}
        pk = prev.get("k200")
        g["date"], g["ok"] = today_str, {}
        g["ref"] = {n: (prev[n] / pk) for n in SIM_RATIO_TOL if prev.get(n) and pk and pk > 0}
    if not g["ref"]:
        return
    guard_end = _shift_hhmm(SIM_RATIO_GUARD_END[:5], _open_shift_sec(today_str)) + ":00"
    if t_str >= guard_end:
        return
    k = point.get("k200")
    if k is None or point.get("stale_k200") or not k > 0:
        return
    for n, tol in SIM_RATIO_TOL.items():
        v, ref = point.get(n), g["ref"].get(n)
        if v is None or not ref or point.get("stale_" + n) or g["ok"].get(n):
            continue
        if abs((float(v) / float(k)) / ref - 1.0) > tol:
            point["stale_" + n] = True
            point["stale_ratio"] = True
        else:
            g["ok"][n] = True


def _secs(t_str: str) -> int:
    h, m, s = map(int, t_str.split(":")); return h * 3600 + m * 60 + s


# ⭐ 2026-10-17 신규: 장중 거래정지(서킷브레이커 등) 감지. 10-15 12:39:50~13:08:22(29분) 지수 -8.02%에서 지수/ETF/인버스/수급이 전부 불변이었는데
# 정지 중 신호 평가·주문이 그대로 나갈 수 있었다. 표본(1분)의 개인/외국인/기관/지수/ETF/인버스가 직전 표본과 모두 같은 상태가 HALT_HOLD_SAMPLES회 이어지면
# 정지로 보고 신호 평가·신규 주문을 보류하고, 값이 다시 바뀌면(재개) 풀어 보류됐던 평가 시각을 재개 시각 기준으로 처리한다(백테스트 v5.43과 동일 규칙).
# 정상 장에서는 이 6개 값이 연속 3분 같을 수 없다(2026-09-28~10-16 13일 점검: 10-15 정지 외 0건). 종가 단일가(15:19:30 이후 시작)는 제외,
# 15:25 종가전 청산(intraday_final_liquidation)은 이 보류와 무관하게 항상 실행한다. 표본 수집이 멈추면(HALT_STALE_SEC) 보류를 풀어 매매가 영구히 막히지 않게 한다.
HALT_HOLD_SAMPLES = 3
HALT_FROM_SEC = 9 * 3600 + 300
HALT_BEFORE_SEC = 15 * 3600 + 19 * 60 + 30
HALT_STALE_SEC = 180
_halt = {"date": None, "streak": 0, "since": None, "halted": False, "wall": 0.0, "spans": []}   # spans: [[정지 시작 초, 재개 초 또는 None]]


def _halt_sig(pt: dict):
    return tuple(pt.get(k) for k in ("prsn", "frgn", "orgn", "idx", "k200", "inv"))


def _halt_step(prev: Optional[dict], pt: dict, quiet: bool = False) -> None:
    """직전 표본(prev)과 새 표본(pt)으로 정지 상태를 갱신한다. quiet=True면 알림 없이 상태만 복원(재시작 시)."""
    h = _halt
    t = _secs(pt["t"])
    same = False
    if prev is not None and pt.get("idx") is not None:
        try:
            same = (_halt_sig(pt) == _halt_sig(prev) and HALT_FROM_SEC <= _secs(prev["t"]) and t < HALT_BEFORE_SEC)
        except Exception:
            same = False
    if same:
        h["streak"] += 1
        if h["streak"] == 1:
            h["since"] = _secs(prev["t"])
        if not h["halted"] and h["streak"] >= HALT_HOLD_SAMPLES:
            h["halted"] = True
            h["spans"].append([h["since"], None])
            msg = f"거래정지 의심({h['since'] // 3600:02d}:{(h['since'] % 3600) // 60:02d}:{h['since'] % 60:02d}부터 지수·ETF·수급 불변) - 신호 평가·신규 주문 보류"
            logger.warning(f"[거래정지] {msg}")
            _set_warning("halt", msg)
            if not quiet:
                notify_alert("warning", msg)
    else:
        if h["halted"]:
            h["halted"] = False
            if h["spans"] and h["spans"][-1][1] is None:
                h["spans"][-1][1] = t
            logger.warning(f"[거래정지] {pt['t']} 값이 다시 바뀜 - 재개로 보고 보류 해제")
            _set_warning("halt", None)
            if not quiet:
                notify_alert("info", f"거래정지 재개 추정({pt['t']}) - 신호 평가·주문 재개")
        h["streak"] = 0
        h["since"] = None
    if t >= HALT_BEFORE_SEC and h["halted"]:      # 종가 단일가 진입 후에는 보류하지 않는다(15:25 청산 보장)
        h["halted"] = False
        if h["spans"] and h["spans"][-1][1] is None:
            h["spans"][-1][1] = t
        _set_warning("halt", None)
    h["wall"] = time.time()


def _halt_update(today_str: str, pt: dict, prev_points: list) -> None:
    try:
        h = _halt
        if h["date"] != today_str:
            h.update(date=today_str, streak=0, since=None, halted=False, wall=0.0, spans=[])
            _set_warning("halt", None)
            _prev = None                                  # 재시작/날짜 변경: 이미 저장된 표본으로 상태를 먼저 복원
            for p in (prev_points or []):
                try:
                    _halt_step(_prev, p, quiet=True)
                except Exception:
                    pass
                _prev = p
        _halt_step(prev_points[-1] if prev_points else None, pt)
    except Exception as e:
        logger.debug(f"[거래정지] 판정 실패(무시): {e}")


def _market_halted() -> bool:
    """정지 의심 중이면 True. 표본 수집이 HALT_STALE_SEC 넘게 멈췄으면 False(보류가 매매를 영구히 막지 않게)."""
    h = _halt
    return bool(h["halted"] and h["date"] == datetime.now(KST).date().isoformat() and time.time() - h["wall"] <= HALT_STALE_SEC)


def _halt_late_sec(slot: int, now_sec: int) -> int:
    """평가 시각(slot)이 지난 시간. 정지 구간 안의 평가 시각이면 재개 시각부터 센다(재개 직후 한 번 처리하도록 - 백테스트의 '재개 시각 체결')."""
    for hs, he in _halt["spans"]:
        if he is not None and hs <= slot < he:
            return max(0, now_sec - he)
    return now_sec - slot


def _append_similarity_history(now: datetime, values: dict, index_value,
                                kospi200_price=None, inverse_price=None,
                                extra: Optional[dict] = None) -> None:
    """⭐ v5.30: 표본을 메모리 캐시(오늘 이력)에 먼저 반영하고(매매 쪽이 즉시 읽음), 디스크 저장(저널 append+fsync / .json 스냅샷)은
    저장 스레드에 맡긴다. 저장이 실패해도 표본은 메모리에 있고 저널 대기열에서 재시도된다(수집 공백 방지).
    캐시 락은 \"메모리 반영\" 순간에만 잡는다(거래정지 알림 같은 느린 계산이 매매 쪽 읽기를 막지 않게). 쓰기 주체는 이 함수를 부르는 수집 스레드 하나뿐."""
    global _sim_cleanup_done_date
    try:
        today_str = now.date().isoformat()
        hist = _sim_cache_doc(today_str)
        _pt = ({
            "t": now.strftime("%H:%M:%S"),
            "prsn": values.get("personal"),
            "frgn": values.get("foreign"),
            "orgn": values.get("institution"),
            "idx": index_value,
            # ⭐ 2026-09-23 신규: 백테스트 시 실제 매매 손익을 재현할 수 있도록,
            # 지수(idx)뿐 아니라 실제 매매 대상인 KOSPI200 ETF(069500)/인버스 ETF(114800)
            # 현재가도 같은 표본 시각에 함께 저장한다.
            "k200": kospi200_price,
            "inv": inverse_price,
        })
        # ⭐ 신규: 외국인/기관 선물 순매수(fut_frgn/fut_orgn), 비차익 프로그램(prog_nonarb), 베이시스(basis)
        if extra:
            _pt.update(extra)
        _det = _pt.pop("_det", None) or {}
        _info = _pt.pop("_info", None) or {}
        _sim_apply_open_guard(today_str, _pt["t"], _pt, _det)
        _sim_apply_ratio_guard(today_str, _pt["t"], _pt)         # 2026-11-19: 지수/KODEX200 비율 기준 시초 stale 표시
        # ⭐ 2026-10-14: 당일 누적 고저는 표본마다, 시가/전일종가는 파일 meta에 1벌만 저장(0은 개장 전 값이라 제외)
        # v5.30: meta 는 복사본에서 갱신하고 메모리 반영 순간에 교체한다(읽는 쪽이 갱신 도중의 meta 를 보지 않게)
        _meta = copy.deepcopy(hist.get("meta") or {"open": {}, "prev_close": {}})
        _meta.setdefault("open", {}); _meta.setdefault("prev_close", {})
        _meta_before = json.dumps(_meta, sort_keys=True, ensure_ascii=False)
        # ⭐ 2026-10-14: 선물 값의 단위(fut_unit: amt=대금/qty=수량)와 선물 종목코드(fut_code)는 meta에 하루 1벌.
        #   값이 중간에 바뀌면(예: 만기일 15:20 근월물 교체) 바뀐 표본에 해당 키를 직접 붙인다.
        for _k, _v in _info.items():
            if _v is None:
                continue
            if _meta.get(_k) is None:
                _meta[_k] = _v
            elif _meta[_k] != _v:
                _pt[_k] = _v
        for _k, _d in _det.items():
            if (_d.get("open") or 0) > 0:
                _meta["open"][_k] = _d["open"]
                if _d.get("high"): _pt[f"{_k}_h"] = _d["high"]
                if _d.get("low"): _pt[f"{_k}_l"] = _d["low"]
            if (_d.get("prev_close") or 0) > 0:
                _meta["prev_close"][_k] = _d["prev_close"]
        _halt_update(today_str, _pt, hist["points"])      # ⭐ 2026-10-17: 거래정지 감지(직전 표본과 6개 값이 모두 같은 상태가 이어지면 보류)
        try:  # 수집 공백 감시: 직전 점과 간격이 길면 경고(분 단위 재구성이 이전 값으로 채워지므로)
            if hist["points"]:
                _last = hist["points"][-1]
                _gap = _secs(_pt["t"]) - _secs(_last["t"])
                if _gap > SIM_GAP_WARN_SEC:
                    _pt["gap_sec"] = _gap      # ⭐ 2026-10-14: 공백을 데이터에도 남긴다(로그만으론 분석 시 못 찾음)
                    logger.warning(f"[유사도] 표본 간격 {_gap}초 공백 ({_last['t']} → {_pt['t']})")
                # ⭐ 2026-10-14: 15:20 이후 투자주체 값 미갱신 표시(10-13은 15:21:36 이후 정지)
                if _pt["t"] >= SIM_FLOW_FREEZE_FROM and all(
                        _pt.get(_f) is not None and _pt.get(_f) == _last.get(_f) for _f in ("prsn", "frgn", "orgn")):
                    _pt["flow_frozen"] = True
                # ⭐ 2026-10-14: 15:20 이후 선물 투자자(순매수·매수·매도)/프로그램 누적값 미갱신 표시. 값이 있는 항목이 전부 직전과 같을 때.
                if _pt["t"] >= SIM_FLOW_FREEZE_FROM:
                    _cf = [_f for _f in SIM_CUM_KEYS if _pt.get(_f) is not None]
                    if _cf and all(_pt.get(_f) == _last.get(_f) for _f in _cf):
                        _pt["cum_frozen"] = True
        except Exception as _e:
            logging.getLogger("main").debug(f"[무시된 예외] {_e!r}")
        if _sim_jstate["fail"] > 0:
            _pt["save_fail_n"] = _sim_jstate["fail"]
        # ⭐ 2026-10-14: 저널에 한 줄 추가(meta가 바뀌었으면 meta 줄 먼저). 실패한 줄은 저장 스레드가 보관했다가 재시도.
        _new_lines = []
        if json.dumps(_meta, sort_keys=True, ensure_ascii=False) != _meta_before or len(hist["points"]) == 0:
            _new_lines.append(json.dumps({"_meta": _meta}, ensure_ascii=False))
        _new_lines.append(json.dumps(_pt, ensure_ascii=False))
        _exist_ts = {p.get("t") for p in hist["points"]}
        _snap_txt = None
        with _sim_cache_lock:                                           # ← 메모리 반영(이 순간부터 매매 쪽이 읽을 수 있다)
            hist["schema"] = SIM_SCHEMA
            hist["meta"] = _meta
            hist["points"].append(_pt)
            del hist["points"][:-SIMILARITY_HISTORY_MAX_POINTS]
            if len(hist["points"]) % SIM_SNAPSHOT_EVERY == 0 or _pt["t"] >= SIM_SNAPSHOT_FROM:
                _snap_txt = json.dumps(hist, ensure_ascii=False)       # 직렬화는 여기서(일관된 시점), 쓰기는 저장 스레드
        # ── 이하 디스크 작업: 캐시 락 밖, 저장 스레드에 위임 ──
        _journal_enqueue(_similarity_journal_path(today_str), _new_lines, SIM_SCHEMA, _sim_jstate, "유사도", _exist_ts)
        if _snap_txt is not None:
            _snapshot_enqueue("sim:" + today_str, _similarity_history_path(today_str), _snap_txt)
        if _sim_cleanup_done_date != today_str:  # 보관기간 정리는 하루 한 번만(파일 압축 등 무거운 일 - 저장 스레드에서)
            _sim_cleanup_done_date = today_str
            _jw_call(_cleanup_old_similarity_history, now.date())
    except Exception as e:
        logger.warning(f"[유사도] 표본 이력 저장 실패 (무시하고 계속 진행): {e}")


def _similarity_points_in_period(points: list, period: dict) -> list:
    """mode="custom"이면 "지금으로부터 minutes분 전 ~ 지금"까지의 표본만 남기고,
    mode="full"이면 전부 그대로 쓴다."""
    if period.get("mode") != "custom":
        return points
    try:
        minutes = float(period.get("minutes") or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return points
    cutoff_str = (datetime.now(KST) - timedelta(minutes=minutes)).strftime("%H:%M:%S")
    return [p for p in points if cutoff_str <= str(p.get("t", ""))]


def _sim_retry(t0, fn, *args):
    """⭐ 2026-10-20: 조회 1회 실패 시 즉시 1회 재시도. 표본 시작(t0) 후 SIM_RETRY_BUDGET_SEC 넘었으면 재시도 없이 그대로 예외."""
    try:
        return fn(*args)
    except Exception:
        if (not SIM_RETRY_ENABLED) or time.time() - t0 > SIM_RETRY_BUDGET_SEC:
            raise
        time.sleep(SIM_RETRY_GAP_SEC)
        return fn(*args)


_trend_good = {"date": None, "v": None, "ts": 0.0}   # v5.31: 직전 투자주체 실측값(조회 실패 시 채우기용)
_sim_good = {"date": None, "v": {}}   # 필드 -> (직전 "실측" 값, 수집 epoch). 채워진 값은 여기 저장하지 않는다.


def _sim_fill_missing(today: str, t_str: str, errs: list, extra: dict, inverse_price):
    """⭐ 2026-10-20: err로 비게 된 값을 직전 실측값/호가 중간값/계산값으로 채운다. (inverse_price, filled) 반환."""
    g = _sim_good
    if g["date"] != today:
        g["date"] = today
        g["v"] = {}
    ts = time.time()
    for _fl in SIM_FILL_GROUPS.values():
        for f in _fl:
            if f != "inv" and extra.get(f) is not None:
                g["v"][f] = (extra[f], ts)
    if extra.get("basis") is not None:
        g["v"]["basis"] = (extra["basis"], ts)
    if inverse_price is not None:
        g["v"]["inv"] = (inverse_price, ts)
    filled = {}
    if (not SIM_FILL_ENABLED) or t_str >= SIM_FLOW_FREEZE_FROM:
        return inverse_price, filled
    keys = {str(e).split(":")[0] for e in errs}

    def _prev(f):
        r = g["v"].get(f)
        return r[0] if r and ts - r[1] <= SIM_FILL_MAX_AGE_SEC else None

    for grp, fl in SIM_FILL_GROUPS.items():
        if grp not in keys:
            continue
        for f in fl:
            if f == "inv":
                if inverse_price is None:
                    try:
                        a, b = float(extra.get("inv_a1")), float(extra.get("inv_b1"))
                    except (TypeError, ValueError):
                        a = b = 0.0
                    if a > 0 and b > 0:
                        inverse_price = (a + b) / 2
                        filled["inv"] = "mid"
                    else:
                        v = _prev("inv")
                        if v is not None:
                            inverse_price = v
                            filled["inv"] = "ffill"
            elif extra.get(f) is None:
                v = _prev(f)
                if v is not None:
                    extra[f] = v
                    filled[f] = "ffill"
    if "basis" in keys and extra.get("basis") is None:
        fp, i2 = extra.get("fut_px"), extra.get("idx200")
        if fp is not None and i2 is not None and "fut_px" not in filled and "idx200" not in keys:
            extra["basis"] = round(fp - i2, 2)
            filled["basis"] = "calc"
        else:
            v = _prev("basis")
            if v is not None:
                extra["basis"] = v
                filled["basis"] = "ffill"
    return inverse_price, filled


_sim_tick_err_ts = 0.0
_sim_last = {"lat": 0.0}   # ⭐ 2026-10-14: 직전 1분 표본의 수집 소요(초) - 5분 표본이 부하를 피하는 데 사용
# ⭐ 2026-10-12: 표본 전체를 건너뛴 횟수/사유를 다음 표본에 실어 보낸다(수집 공백 원인 추적용)
_sim_skip = {"n": 0, "why": None}


def _similarity_sample_and_record(kis) -> None:
    """⭐ 2026-09-23 신규: 유사도(지수 vs 개인/외국인/기관 방향 일치율) 측정을 위한 전용 표본
    수집. 매매간격(대시보드 설정, intraday_trend_check_and_trade의 체크/매매 주기)과 완전히
    무관하게 항상 SIMILARITY_SAMPLE_INTERVAL_SEC(1분) 고정 간격으로 코스피 지수/투자주체
    순매수를 조회해 표본을 하나 남긴다. 매매 판단에는 전혀 관여하지 않는다(신호/원장/주문
    로직과 완전 분리 - intraday_trend_check_and_trade와 독립적으로 동작).

    표본을 수집(=API 조회)할지는 get_similarity_period()로 정해진 측정 기간에 달려 있다:
    전체(09:00~장중 체크 종료) 또는 대시보드에서 지정한 기간. 그 구간 밖에서는 조회 자체를
    건너뛴다(불필요한 API 호출 방지). 조회 실패는 다음 체크/매매(intraday_trend_check_and_trade)를
    막지 않도록 여기서만 조용히 넘어간다.
    """
    global _last_similarity_sample_ts, _sim_tick_err_ts
    if time.time() - _sim_tick_err_ts < SIM_ERR_COOLDOWN_SEC:      # 2026-10-10: 60→20초, v5.30: 10초(일시 오류 뒤 한 분 통째로 비는 공백 완화)
        return
    try:
        now = datetime.now(KST)
        if not is_trading_day(now.date()):
            return
        # ⭐ 개선: "1분 지났는지"부터 먼저 확인(로컬 계산, API/대시보드 호출 없음).
        # 이 함수는 2초마다 호출되므로, 대시보드 조회(get_similarity_period())를 뒤에 두면
        # 대시보드가 잠깐 죽어있을 때도 2초 간격으로 계속 재시도하며 경고 로그가 쏟아진다.
        # 순서를 바꿔 대시보드 조회 자체를 1분에 한 번만 하도록 한다(정상 동작은 동일).
        if time.time() - _last_similarity_sample_ts < SIMILARITY_SAMPLE_INTERVAL_SEC:
            return
        now_str = now.strftime("%H:%M")
        period = get_similarity_period()
        if not _in_similarity_window(now_str, period):
            return
        _last_similarity_sample_ts = _sim_due_anchor(time.time())  # 실패해도 다음 1분까지는 재시도 안 함(과호출 방지). v5.30: 드리프트 없는 분 간격
        _sample_t0 = time.time()
        _errs = []   # ⭐ 2026-10-12: 이번 표본에서 실패(None 처리)된 항목명. 조용히 넘어가지 않도록 점에 기록
        _ofs = {}    # ⭐ 2026-10-12: 항목별 응답 도착 시각(표본 시작 후 경과초) - 현재가/호가 시점 차이 분석용

        _trend_ffilled = False
        try:
            # ⭐ v5.31: 즉시 1회 재시도(_sim_retry) -> 그래도 실패하면 직전 실측값으로 채워 표본을 남긴다(종전: 표본 전체 폐기 = idx/ETF 가격까지 그 분이 빔)
            trend = _sim_retry(_sample_t0, get_investor_trend_market, kis, INTRADAY_TREND_MARKET_CODE)
            values = {k: _trend_val(trend, k) for k in STRATEGY_KEYS}
            if any(v is not None for v in values.values()):
                _trend_good.update({"date": now.date().isoformat(), "v": dict(values), "ts": time.time()})
        except Exception as e:
            if (SIM_FILL_ENABLED and _trend_good.get("v") and _trend_good.get("date") == now.date().isoformat()
                    and time.time() - _trend_good["ts"] <= SIM_FILL_MAX_AGE_SEC
                    and now.strftime("%H:%M:%S") < SIM_FLOW_FREEZE_FROM):
                values = dict(_trend_good["v"])
                _trend_ffilled = True
                _errs.append("trend")
                logger.warning(f"[유사도] 투자주체 조회 실패 - 직전 값({int(time.time() - _trend_good['ts'])}초 전)으로 채워 표본 유지: {e}")
            else:
                logger.debug(f"[유사도] 투자주체 조회 실패(이번 표본 건너뜀): {e}")
                _sim_skip["n"] += 1; _sim_skip["why"] = ("trend:" + str(e))[:80]
                _last_similarity_sample_ts = time.time() - (SIMILARITY_SAMPLE_INTERVAL_SEC - SIM_FAIL_RETRY_SEC)      # 2026-10-10: 10초 뒤 재시도 → v5.30: SIM_FAIL_RETRY_SEC(5초)
                return
        # ⭐ 2026-10-14(v5.22 패치): _det 를 아래(ETF 조회부)에서 선언해 이 지점에서 UnboundLocalError가 나고,
        #   except 가 index_value 를 None 으로 덮어 코스피 종합(idx)이 하루 종일 비던 버그 수정 -> 사용 전에 선언한다.
        _det = {}   # 지수/ETF 시가·고저·전일종가(기존 응답에서 추출, 추가 호출 없음)
        try:
            index_value = _sim_retry(_sample_t0, get_index_price, kis, INTRADAY_INDEX_CODE)     # 일시 실패 1회 재시도(예산 내)
            if get_index_detail is not None:
                try:
                    _det["idx"] = get_index_detail(kis, INTRADAY_INDEX_CODE)
                except Exception as _e_det:      # 시가·고저 보조값 실패가 지수 값 자체를 버리지 않게 분리
                    logger.debug(f"[유사도] 지수 상세 추출 실패(지수 값은 유지): {_e_det}")
        except Exception as e:
            index_value = None
            _errs.append("idx")
            logger.debug(f"[유사도] 지수 조회 실패(이번 표본의 지수만 비움): {e}")

        # ⭐ 2026-09-23 신규: 백테스트용 - 지수뿐 아니라 실제 매매 대상인 KOSPI200/인버스
        # ETF 현재가도 같은 표본 시각에 조회해 남긴다. 실패해도 이번 표본의 해당 값만
        # 비우고(None) 나머지 표본 수집은 그대로 진행한다.
        # ⭐ 2026-10-12 변경: 현재가→호가를 종목별로 "연달아" 조회한다. 종전에는 현재가 두 번 뒤에
        # 다른 API 여럿을 거쳐 호가를 조회해, 현재가가 매수1~매도1 범위를 벗어나는 표본이 많았다
        # (10-12 KODEX200 51%). 현재가 응답의 누적거래량(acml_vol)도 추가 호출 없이 함께 저장한다.
        _etf_px = {"k200": None, "inv": None}
        _etf_extra = {}

        def _ff(v):
            try:
                return float(str(v).replace(",", ""))
            except (TypeError, ValueError):
                return None

        def _fetch_etf_px_ob(_tag, _sym):
            try:
                _pd = _sim_retry(_sample_t0, _get_price_quick, kis, _sym)
                _o = _pd.get("output", {}) or {}
                _p = float(_o.get("stck_prpr", 0))
                _etf_px[_tag] = _p if _p > 0 else None
                _det[_tag] = {"open": _ff(_o.get("stck_oprc")), "high": _ff(_o.get("stck_hgpr")),
                              "low": _ff(_o.get("stck_lwpr")), "prev_close": _ff(_o.get("stck_sdpr"))}
                try:
                    _v = float(_o.get("acml_vol"))
                    _etf_extra[f"{_tag}_vol"] = int(_v) if _v >= 0 else None
                except (TypeError, ValueError):
                    _etf_extra[f"{_tag}_vol"] = None
            except Exception as e:
                _errs.append(f"{_tag}_px")
                _etf_extra[f"{_tag}_vol"] = None
                logger.debug(f"[유사도] {_sym} 현재가 조회 실패(이번 표본만 비움): {e}")
            _ofs[f"o_{_tag}px"] = round(time.time() - _sample_t0, 2)
            for _f in ("a1", "b1", "aq1", "bq1"):
                _etf_extra[f"{_tag}_{_f}"] = None
            if get_etf_orderbook is not None:
                try:
                    _ob = _sim_retry(_sample_t0, get_etf_orderbook, kis, _sym) or {}
                    for _f in ("a1", "b1", "aq1", "bq1"):
                        _etf_extra[f"{_tag}_{_f}"] = _ob.get(_f)
                except Exception as e:
                    _errs.append(f"{_tag}_ob")
                    logger.debug(f"[유사도] {_sym} 호가 조회 실패(이번 표본만 비움): {e}")
                _ofs[f"o_{_tag}ob"] = round(time.time() - _sample_t0, 2)

        _fetch_etf_px_ob("k200", KOSPI200_SYMBOL)
        _fetch_etf_px_ob("inv", INVERSE_SYMBOL)
        kospi200_price = _etf_px["k200"]
        inverse_price = _etf_px["inv"]

        # ⭐ 2026-10-15: 선물 시세/호가를 ETF 조회 직후로 앞당기기 위해 extra/_info 선언을 이 위치로 이동
        extra = {"fut_frgn": None, "fut_orgn": None, "prog_nonarb": None, "basis": None}
        _info = {}   # ⭐ 2026-10-14: 파일 meta로 올라갈 값(선물 투자자 단위/선물 종목코드)

        # ⭐ 2026-10-15 이동: 마감 구간 지연(lat 7~15초)으로 fut_ob:skip 12회 발생 -> ETF 호가 직후로 앞당김(시점 정렬 + skip 방지)
        # ⭐ 2026-10-11 신규: 선물 가격/누적거래량/미결제약정(어느 쪽이 먼저 움직이는지 확인용)
        extra["fut_px"] = extra["fut_vol"] = extra["fut_oi"] = None
        if get_futures_quote is not None:
            try:
                _fq = _sim_retry(_sample_t0, get_futures_quote, kis) or {}
                extra["fut_px"] = _fq.get("px")
                extra["fut_vol"] = _fq.get("vol")
                extra["fut_oi"] = _fq.get("oi")
                if _fq.get("code"):
                    _info["fut_code"] = _fq.get("code")
            except Exception as e:
                _errs.append("fut_q")
                logger.debug(f"[유사도] 선물 시세 조회 실패(이번 표본만 비움): {e}")

        # ⭐ 2026-10-14 신규: 선물 매수1/매도1 호가·잔량(선물 시세 직후 연달아 조회해 시점 차이 최소화).
        for _f in ("a1", "b1", "aq1", "bq1"):
            extra[f"fut_{_f}"] = None
        if get_futures_orderbook is not None:
            if time.time() - _sample_t0 > SIM_FUT_OB_BUDGET_SEC:
                _errs.append("fut_ob:skip")
            else:
                try:
                    _fo = _sim_retry(_sample_t0, get_futures_orderbook, kis) or {}
                    for _f in ("a1", "b1", "aq1", "bq1"):
                        extra[f"fut_{_f}"] = _fo.get(_f)
                    if _fo.get("code") and "fut_code" not in _info:
                        _info["fut_code"] = _fo.get("code")
                except Exception as e:
                    _errs.append("fut_ob")
                    logger.debug(f"[유사도] 선물 호가 조회 실패(이번 표본만 비움): {e}")
                _ofs["o_futob"] = round(time.time() - _sample_t0, 2)

        # ⭐ 신규: 선물 투자자/비차익 프로그램/베이시스. 항목별로 독립 실패 시 해당 값만 None.
        if get_futures_investor_trend is not None:
            try:
                _ft = _sim_retry(_sample_t0, get_futures_investor_trend, kis) or {}
                extra["fut_frgn"] = _ft.get("foreign")
                extra["fut_orgn"] = _ft.get("institution")
                _info["fut_unit"] = _ft.get("unit")
                for _k in ("personal", "individual"):   # ⭐ 2026-10-12: 클라이언트가 개인 값을 주는 경우에만 저장
                    if _k in _ft:
                        extra["fut_prsn"] = _ft.get(_k); break
                # ⭐ 2026-10-14: 외국인/기관 선물 매수·매도 분리. 클라이언트가 같은 응답에 담아주면 추가 호출 0회.
                _fsp = {k: _ft.get(k) for k in ("foreign_buy", "foreign_sell", "institution_buy", "institution_sell")}
                extra["fut_frgn_b"] = _fsp.get("foreign_buy")
                extra["fut_frgn_s"] = _fsp.get("foreign_sell")
                extra["fut_orgn_b"] = _fsp.get("institution_buy")
                extra["fut_orgn_s"] = _fsp.get("institution_sell")
            except Exception as e:
                _errs.append("fut_inv")
                logger.debug(f"[유사도] 선물 투자자 조회 실패(이번 표본만 비움): {e}")
        # ⭐ 2026-10-14: 차익/비차익을 한 번에 주는 get_program_trade_all이 있으면 그걸로(호출 증가 0회).
        #   없으면(구버전 kis_client) 기존 비차익 호출만 하고 차익은 비운다.
        extra["prog_arb"] = None
        _prog_done = False
        if get_program_trade_all is not None:
            try:
                _pa = _sim_retry(_sample_t0, get_program_trade_all, kis) or {}
                extra["prog_nonarb"] = _pa.get("nonarb")
                extra["prog_arb"] = _pa.get("arb")
                _prog_done = True
            except Exception as e:
                _errs.append("prog")
                logger.debug(f"[유사도] 프로그램(차익/비차익) 조회 실패(이번 표본만 비움): {e}")
        if not _prog_done:
            if get_program_trade_nonarb is not None:
                try:
                    extra["prog_nonarb"] = _sim_retry(_sample_t0, get_program_trade_nonarb, kis)
                except Exception as e:
                    _errs.append("prog")
                    logger.debug(f"[유사도] 비차익 프로그램 조회 실패(이번 표본만 비움): {e}")
        if get_futures_basis is not None:
            try:
                extra["basis"] = _sim_retry(_sample_t0, get_futures_basis, kis)
            except Exception as e:
                _errs.append("basis")
                logger.debug(f"[유사도] 베이시스 조회 실패(이번 표본만 비움): {e}")

        # ⭐ 2026-10-11 신규: KOSPI200 지수(idx200) - idx(코스피 종합)와 KODEX200 괴리 확인용
        extra["idx200"] = None
        try:
            # ⭐ v5.27: get_futures_basis()가 방금 KOSPI200(2001) 지수를 조회했으면 그 값을 재사용한다(20초 이내)
            extra["idx200"] = (get_index_price_recent(kis, SIM_IDX200_CODE, 20.0) if get_index_price_recent is not None
                               else get_index_price(kis, SIM_IDX200_CODE))
            if get_index_detail is not None:
                _det["idx200"] = get_index_detail(kis, SIM_IDX200_CODE)
        except Exception as e:
            _errs.append("idx200")
            logger.debug(f"[유사도] KOSPI200 지수 조회 실패(이번 표본만 비움): {e}")

        # ⭐ 2026-10-11 신규: ETF iNAV/괴리율 (호가·잔량은 2026-10-12부터 위에서 현재가와 연달아 조회)
        for _tag, _sym in (("k200", KOSPI200_SYMBOL), ("inv", INVERSE_SYMBOL)):
            extra[f"nav_{_tag}"] = None
            extra[f"dprt_{_tag}"] = None
            if get_etf_nav is not None:
                try:
                    _nv = get_etf_nav(kis, _sym) or {}
                    extra[f"nav_{_tag}"] = _nv.get("nav")
                    extra[f"dprt_{_tag}"] = _nv.get("dprt")
                except Exception as e:
                    _errs.append(f"nav_{_tag}")
                    logger.debug(f"[유사도] {_sym} iNAV 조회 실패(이번 표본만 비움): {e}")

        # ⭐ 수집 소요 기록 - 마감 단일가 구간 수집 공백(약 200초) 원인 추적용
        extra["lat"] = round(time.time() - _sample_t0, 2)
        _sim_last["lat"] = extra["lat"]
        extra["_det"] = _det
        extra["_info"] = _info
        extra.update(_etf_extra)
        extra.update(_ofs)
        try:   # ⭐ 2026-10-20: 재시도로도 못 채운 값 보완(err는 그대로 남김)
            inverse_price, _filled = _sim_fill_missing(now.date().isoformat(), now.strftime("%H:%M:%S"),
                                                       _errs, extra, inverse_price)
            if _filled:
                extra["filled"] = ",".join(f"{k}:{v}" for k, v in _filled.items())
        except Exception as _e_fill:
            logger.debug(f"[유사도] 빈값 채우기 실패(무시): {_e_fill}")
        if _trend_ffilled:
            extra["filled"] = (extra["filled"] + "," if extra.get("filled") else "") + "trend:ffill"
        if _errs:
            extra["err"] = ",".join(_errs)
        if _sim_skip["n"]:
            extra["skip_n"] = _sim_skip["n"]; extra["skip_why"] = _sim_skip["why"]
            _sim_skip["n"] = 0; _sim_skip["why"] = None

        _append_similarity_history(now, values, index_value, kospi200_price, inverse_price, extra)
    except Exception as e:
        _sim_tick_err_ts = time.time()
        _sim_skip["n"] += 1; _sim_skip["why"] = ("outer:" + str(e))[:80]
        logger.error(f"[유사도] 표본 수집 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-14 신규(4~5번): 5분 주기 B계층 표본 - 시장 폭, 삼성전자/SK하이닉스, VKOSPI, 풋콜 거래량비.
# 1분 표본과 파일·주기를 분리해(호출 +3~5회/5분) 1분 표본 수집 소요(lat)와 공백 위험에 영향을 주지 않는다.
#   - 1분 표본 사이(시작 후 SLOW_MIN_OFFSET_SEC~SLOW_MAX_OFFSET_SEC 구간)에만 실행해 1분 표본과 겹치지 않게 한다.
#   - 직전 1분 표본의 lat가 SLOW_SKIP_IF_LAT_OVER 초과면 이번 5분 표본은 미룬다(부하 완화).
#   - 항목별 독립 실패(None + err), 전부 실패하면 SLOW_RETRY_SEC 뒤 재시도.
# 파일: intraday_slow_samples_YYYY-MM-DD.json  {"date","schema","points":[{t, lat, brd_*, ss_*, hx_*, vkospi, pc_*}]}
SLOW_SAMPLE_ENABLED = True
SLOW_SAMPLE_INTERVAL_SEC = 300
SLOW_RETRY_SEC = 60
SLOW_MIN_OFFSET_SEC = 15
SLOW_MAX_OFFSET_SEC = 45
SLOW_SKIP_IF_LAT_OVER = 8.0
SLOW_SNAPSHOT_EVERY = 3      # 5분 표본도 1분 표본과 같은 저널(.jsonl)+스냅샷(.json) 구조. 스냅샷은 이 개수마다 + 장 종료 무렵 매 표본
SLOW_DEFER_ONLY_IF_SHARED_THREAD = True   # v5.32: 수집 스레드가 분리돼 있으면(기본) 1분 표본이 느려도 5분 표본을 미루지 않는다(모의서버 lat≈8초면 5분 표본이 3분씩 늦어졌다)
SLOW_MAX_DEFER = 3           # 직전 1분 표본이 느려 이만큼 연속으로 미뤘으면 이번엔 강제로 수집(5분 표본이 하루 종일 비는 것 방지)
SLOW_OPEN_WARM_SEC = 60      # 개장 후 이 초 이내 5분 표본은 warm(전일값 혼입 가능) 표시
SLOW_SAMPLES_PREFIX = "intraday_slow_samples_"
SLOW_BREADTH_CODES = (("0001", "kospi"),)           # (업종코드, 필드 접두어). KOSPI200도 보려면 ("2001","k200")를 추가(+1회)
# ⭐ 2026-10-14(v5.22 패치): 2종목 -> 10종목. 시총 순위는 시점마다 바뀌므로 아래 튜플을 직접 조정해도 된다
#   (접두어는 2글자 고유값, 백테스트는 "*_chg" 필드를 자동 인식해 합성 등락을 만든다). 종목당 +1회/5분 호출.
SLOW_STOCKS = (("005930", "ss"), ("000660", "hx"),            # 삼성전자 / SK하이닉스
               ("373220", "lg"), ("207940", "sb"),            # LG에너지솔루션 / 삼성바이오로직스
               ("005380", "hd"), ("000270", "ki"),            # 현대차 / 기아
               ("105560", "kb"), ("012450", "ha"),            # KB금융 / 한화에어로스페이스
               ("034020", "dw"), ("035420", "nv"))            # 두산에너빌리티 / NAVER
SLOW_SAMPLE_BUDGET_SEC = 25.0                                   # ⭐ v5.27(E4): 5분 표본 전체 수집 예산(초). 넘으면 남은 종목/항목은 건너뛰고 err에 "*_skip" 기록
SLOW_STOCK_GAP_SEC = 0.12                                      # 종목 조회 사이 간격(초) - 초당 호출 제한 완화
SLOW_FX_ENABLED = True                                         # USD/KRW(fx_usdkrw) 수집. 끄려면 False
SLOW_SAMPLES_SCHEMA = {
    "t": "표본 수집 시작 KST 시각(HH:MM:SS)",
    "lat": "5분 표본 전체 수집 소요(초)",
    "brd_{kospi}_{up|down|flat|up_lmt|down_lmt}": "상승/하락/보합/상한/하한 종목수 - 순간값",
    "{ss|hx|lg|sb|hd|ki|kb|ha|dw|nv}_px/_chg/_vol": "SLOW_STOCKS 종목(삼성전자 ss·SK하이닉스 hx·LG에너지솔루션 lg·삼성바이오 sb·현대차 hd·기아 ki·KB금융 kb·한화에어로 ha·두산에너빌리티 dw·NAVER nv) 현재가(원) / 전일대비율(%) / 당일 누적거래량(주)",
    "fx_usdkrw": "원/달러 환율(원) - 순간값 (2026-10-14 신규, 해외시세 API 미지원/심볼 불일치면 None + err에 fx)",
    "vkospi": "VKOSPI 현재값 - 순간값",
    "pc_call_vol/pc_put_vol/pc_ratio": "옵션 콜/풋 거래량(계약, 당일 누적)과 풋/콜 비율(pc_put_vol/pc_call_vol)",
    "warm": "개장 후 SLOW_OPEN_WARM_SEC 이내 표본. 시장 폭/누적거래량 등에 전일값이 섞일 수 있어 분석 제외 권장",
    "stale_{ss|hx}": "해당 종목 당일 시가가 0(체결 전)이라 현재가를 None으로 저장했다는 표시",
    "deferred_n": "직전 1분 표본의 lat가 커서 이 표본을 미룬 횟수(SLOW_MAX_DEFER 도달로 강제 수집된 경우에만 기록)",
    "err": "조회 실패해 None이 된 항목명(쉼표 구분)",
}
_slow_state = {"last_ts": 0.0, "date": None, "defer_n": 0, "defer_for": 0.0}


def _slow_samples_path(date_str: str) -> str:
    return os.path.join(DAY_DIR, f"{SLOW_SAMPLES_PREFIX}{date_str}.json")


def _to_float(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _slow_sample_and_record(kis) -> None:
    if not SLOW_SAMPLE_ENABLED:
        return
    st = _slow_state
    try:
        if time.time() - st["last_ts"] < SLOW_SAMPLE_INTERVAL_SEC:
            return
        now = datetime.now(KST)
        if not is_trading_day(now.date()):
            return
        today_str = now.date().isoformat()
        now_str = now.strftime("%H:%M")
        start = _shift_hhmm("09:00", _open_shift_sec(today_str))
        if not (start <= now_str <= SIMILARITY_WINDOW_END_TIME):
            return
        # 1분 표본과 겹치지 않는 구간에서만 실행(첫 1분 표본이 아직 없으면 대기)
        _since = time.time() - _last_similarity_sample_ts
        if _last_similarity_sample_ts <= 0 or not (SLOW_MIN_OFFSET_SEC <= _since <= SLOW_MAX_OFFSET_SEC):
            return
        _deferred = 0
        _shared = not (COLLECTOR_THREAD_ENABLED and COLLECTOR_SLOW_SEPARATE_THREAD)
        if _sim_last["lat"] > SLOW_SKIP_IF_LAT_OVER and (_shared or not SLOW_DEFER_ONLY_IF_SHARED_THREAD):
            # 같은 1분 표본에 대해선 2초 틱마다 호출되므로 "1분 표본당 1회"로만 미룸 횟수를 센다
            if st["defer_for"] != _last_similarity_sample_ts:
                st["defer_for"] = _last_similarity_sample_ts
                st["defer_n"] += 1
                logger.debug(f"[5분표본] 직전 1분 표본 lat={_sim_last['lat']}s > {SLOW_SKIP_IF_LAT_OVER}s - 이번 회차 미룸({st['defer_n']}/{SLOW_MAX_DEFER})")
            if st["defer_n"] <= SLOW_MAX_DEFER:
                return
            _deferred = st["defer_n"] - 1
        st["defer_n"] = 0
        st["last_ts"] = time.time()
        t0 = time.time()
        pt, errs = {"t": now.strftime("%H:%M:%S")}, []
        if _deferred:
            pt["deferred_n"] = _deferred
        _open_t = _shift_hhmm("09:00", _open_shift_sec(today_str)) + ":00"
        if _open_t <= pt["t"] and _secs(pt["t"]) - _secs(_open_t) < SLOW_OPEN_WARM_SEC:
            pt["warm"] = True

        if get_market_breadth is not None:
            for _code, _pre in SLOW_BREADTH_CODES:
                try:
                    _b = get_market_breadth(kis, _code) or {}
                    for _f in ("up", "down", "flat", "up_lmt", "down_lmt"):
                        pt[f"brd_{_pre}_{_f}"] = _b.get(_f)
                except Exception as e:
                    errs.append(f"brd_{_pre}")
                    logger.debug(f"[5분표본] 시장 폭({_code}) 조회 실패: {e}")

        for _i_s, (_sym, _pre) in enumerate(SLOW_STOCKS):
            pt[f"{_pre}_px"] = pt[f"{_pre}_chg"] = pt[f"{_pre}_vol"] = None
            if time.time() - t0 > SLOW_SAMPLE_BUDGET_SEC:     # ⭐ v5.27(E4): KIS 장애 시 단일 스레드 장시간 정지 방지
                errs.append(f"{_pre}_skip")
                continue
            if _i_s > 0 and SLOW_STOCK_GAP_SEC > 0:
                time.sleep(SLOW_STOCK_GAP_SEC)
            try:
                _o = (_get_price_quick(kis, _sym) or {}).get("output", {}) or {}
                _p = _to_float(_o.get("stck_prpr"))
                pt[f"{_pre}_px"] = _p if _p and _p > 0 else None
                if _to_float(_o.get("stck_oprc")) == 0:      # 시가 0 = 아직 체결 전 -> 값은 전일값
                    pt[f"{_pre}_px"] = None
                    pt[f"stale_{_pre}"] = True
                pt[f"{_pre}_chg"] = _to_float(_o.get("prdy_ctrt"))
                _v = _to_float(_o.get("acml_vol"))
                pt[f"{_pre}_vol"] = int(_v) if _v is not None and _v >= 0 else None
            except Exception as e:
                errs.append(f"{_pre}_px")
                logger.debug(f"[5분표본] {_sym} 현재가 조회 실패: {e}")

        # VKOSPI 업종코드가 비어 있으면(미설정) 조회/키/err 모두 생략해 매 점마다 같은 오류가 찍히지 않게 한다
        if get_vkospi is not None and getattr(kis, "VKOSPI_INDEX_CODE", True):
            pt["vkospi"] = None
            try:
                if time.time() - t0 > SLOW_SAMPLE_BUDGET_SEC:
                    raise TimeoutError("5분 표본 예산 초과 - 건너뜀")
                pt["vkospi"] = _to_float(get_vkospi(kis))
            except Exception as e:
                errs.append("vkospi")
                logger.debug(f"[5분표본] VKOSPI 조회 실패: {e}")

        pt["fx_usdkrw"] = None
        if SLOW_FX_ENABLED and get_usdkrw is not None:
            try:
                if time.time() - t0 > SLOW_SAMPLE_BUDGET_SEC:
                    raise TimeoutError("5분 표본 예산 초과 - 건너뜀")
                pt["fx_usdkrw"] = _to_float(get_usdkrw(kis))
            except Exception as e:
                errs.append("fx")
                logger.debug(f"[5분표본] USD/KRW 조회 실패: {e}")

        pt["pc_call_vol"] = pt["pc_put_vol"] = pt["pc_ratio"] = None
        if get_putcall_volume_ratio is not None:
            try:
                if time.time() - t0 > SLOW_SAMPLE_BUDGET_SEC:
                    raise TimeoutError("5분 표본 예산 초과 - 건너뜀")
                _pc = get_putcall_volume_ratio(kis) or {}
                _c, _p = _to_float(_pc.get("call_vol")), _to_float(_pc.get("put_vol"))
                pt["pc_call_vol"], pt["pc_put_vol"] = _c, _p
                if _c and _c > 0 and _p is not None:
                    pt["pc_ratio"] = round(_p / _c, 4)
            except Exception as e:
                errs.append("putcall")
                logger.debug(f"[5분표본] 풋콜 거래량 조회 실패: {e}")

        pt["lat"] = round(time.time() - t0, 2)
        if errs:
            pt["err"] = ",".join(errs)
        _vals = [v for k, v in pt.items() if k not in ("t", "lat", "err", "warm", "deferred_n") and not k.startswith("stale_")]
        if all(v is None for v in _vals):          # 전부 실패 -> 1분 뒤 재시도, 빈 점은 저장하지 않음
            st["last_ts"] = time.time() - (SLOW_SAMPLE_INTERVAL_SEC - SLOW_RETRY_SEC)
            logger.warning(f"[5분표본] 전 항목 실패/미지원 - {SLOW_RETRY_SEC}초 후 재시도: {pt.get('err')}")
            return

        path = _slow_samples_path(today_str)
        jpath = path[:-len(".json")] + ".jsonl"
        doc = _slow_cache_doc(today_str, path, jpath, now)        # ⭐ v5.30: 5분마다 저널 전체를 다시 읽지 않고 메모리 캐시 사용
        if _slow_jstate["fail"] > 0:
            pt["save_fail_n"] = _slow_jstate["fail"]
        _snap_txt = None
        with _slow_cache_lock:
            _ex_ts = {x.get("t") for x in doc["points"]}
            doc["points"].append(pt)
            if len(doc["points"]) % SLOW_SNAPSHOT_EVERY == 0 or pt["t"] >= SIM_SNAPSHOT_FROM:
                doc["schema"] = SLOW_SAMPLES_SCHEMA
                _snap_txt = json.dumps(doc, ensure_ascii=False)
        _journal_enqueue(jpath, [json.dumps(pt, ensure_ascii=False)], SLOW_SAMPLES_SCHEMA, _slow_jstate, "5분표본", _ex_ts)
        if _snap_txt is not None:
            _snapshot_enqueue("slow:" + today_str, path, _snap_txt)
    except Exception as e:
        logger.warning(f"[5분표본] 수집 오류(무시): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-14 신규: 장 마감 후 분봉 OHLCV 일괄 수집(1분 표본은 순간값이라 분 내 고저·체결량이 없다).
# 장중 부하 0: MINUTE_BARS_AFTER 이후 하루 1회(실패 시 MINUTE_BARS_RETRY_SEC 간격으로 최대 3회).
# 대상: KODEX200/인버스 ETF, 코스피(0001)/KOSPI200(2001) 지수, 미니 선물. 항목별 독립 실패(성공분만 저장).
# 파일: intraday_minute_bars_YYYY-MM-DD.json  {"date","bars":{"k200":[{t,o,h,l,c,v}...],...},"err":{...}}
MINUTE_BARS_PREFIX = "intraday_minute_bars_"
MINUTE_BARS_AFTER = "15:50:00"   # ⭐ v5.23: 15:40→15:50 (미니선물 마감 15:45 이후 수집). 개장 순연일엔 그만큼 뒤로 민다
MINUTE_BARS_RETRY_SEC = 300
MINUTE_BARS_MAX_TRIES = 3
_minute_bars_state = {"date": None, "tries": 0, "next_ts": 0.0, "done": False, "bars": {}}


def _minute_bars_path(date_str: str) -> str:
    return os.path.join(DAY_DIR, f"{MINUTE_BARS_PREFIX}{date_str}.json")


# ---------------------------------------------------------------
# ⭐ v5.23 신규: 지수 분봉 장중 누적. 지수 분봉 API(FHKUP03500200)는 시각 지정(페이징)이 안 돼 1회 호출에 최근 약 100건만
# 돌려준다 -> 장 마감 후 한 번만 받으면 장 전체(390분)가 채워지지 않는다. 장중에 주기적으로 받아 누적(분 키로 병합, 나중 값 우선)하고
# 마감 후 수집 때 마지막 조회분과 합쳐 저장한다. 호출 비용: 지수 2종 × 20분 주기 = 약 6회/시간.
# ---------------------------------------------------------------
INDEX_BARS_ACC_ENABLED = True
INDEX_BARS_ACC_INTERVAL_SEC = 1200
# ⭐ 2026-10-19: 미니선물 분봉("fut")도 같은 방식으로 누적. 선물 분봉 API도 1회에 최근 약 100건만 줘서 마감 후 한 번만 받으면
#   오전 분봉이 비었다(2026-10-19 분봉 파일: 14:04~15:45만 존재 -> 오전 오염 표본을 실제 값으로 복원하지 못함).
_BARS_ACC_NAMES = ("idx", "idx200", "fut")
_index_bars_acc = {"date": None, "next_ts": 0.0, "bars": {"idx": {}, "idx200": {}, "fut": {}}}


def _idx_acc_path(date_str: str) -> str:
    return os.path.join(DAY_DIR, f"minute_bars_idx_acc_{date_str}.json")


def _idx_acc_load(today_str: str) -> None:
    """오늘 날짜 누적분을 메모리에 준비한다(날짜가 바뀌면 초기화, 재시작 시 파일에서 복원)."""
    a = _index_bars_acc
    if a["date"] == today_str:
        return
    a.update({"date": today_str, "next_ts": 0.0, "bars": {nm: {} for nm in _BARS_ACC_NAMES}})
    try:
        p = _idx_acc_path(today_str)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                raw = json.load(f)
            for nm in _BARS_ACC_NAMES:
                for b in ((raw.get("bars") or {}).get(nm) or []):
                    if isinstance(b, dict) and b.get("t"):
                        a["bars"][nm][b["t"]] = b
    except Exception as e:
        logger.debug(f"[분봉누적] 복원 실패(무시): {e}")


def _idx_acc_merge(name: str, fresh, max_t: Optional[str] = None) -> list:
    """fresh(새로 받은 분봉 리스트)를 누적분에 병합(같은 분이면 새 값 우선)하고 시간순 전체를 돌려준다.
    max_t(HHMMSS)를 주면 그보다 늦은 시각의 봉은 버린다(장 초반 API가 전일 봉을 섞어 줄 가능성 방어)."""
    d = _index_bars_acc["bars"][name]
    for b in fresh or []:
        if isinstance(b, dict) and b.get("t") and (max_t is None or b["t"] <= max_t):
            d[b["t"]] = b
    return sorted(d.values(), key=lambda x: x["t"])


def _idx_bars_job(kis, name: str, code: str) -> list:
    """장 마감 후 지수 분봉: 마지막 조회분 + 장중 누적분 병합. 조회가 실패해도 누적분이 있으면 그것을 쓴다."""
    fresh, err = None, None
    try:
        fresh = get_minute_bars_index(kis, code)
    except Exception as e:
        err = e
    merged = _idx_acc_merge(name, fresh)
    if merged:
        return merged
    if err is not None:
        raise err
    return []


def _fut_bars_job(kis, today_yyyymmdd: str) -> list:
    """⭐ 2026-10-19: 장 마감 후 선물 분봉 = 마지막 조회분 + 장중 누적분 병합(지수와 동일 방식). 조회 실패 시 누적분 사용."""
    fresh, err = None, None
    try:
        fresh = get_minute_bars_futures(kis, today_yyyymmdd)
    except Exception as e:
        err = e
    merged = _idx_acc_merge("fut", fresh)
    if merged:
        return merged
    if err is not None:
        raise err
    return []


def _accumulate_index_bars(kis) -> None:
    """메인 루프(2초) 단계: 거래시간 중 INDEX_BARS_ACC_INTERVAL_SEC마다 지수 분봉을 받아 누적한다."""
    if not INDEX_BARS_ACC_ENABLED or get_minute_bars_index is None:
        return
    a = _index_bars_acc
    if time.time() < a["next_ts"]:
        return
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    today_str = now.date().isoformat()
    hms = now.strftime("%H:%M:%S")
    start = _shift_hhmm("09:10", _open_shift_sec(today_str)) + ":00"
    if hms < start or hms > "15:35:00":
        return
    # ⭐ v5.24: 단일 스레드 루프 - 호출이 막히면 1분 표본/전략 평가 표본이 빈다. 분 경계(±10초)와 개장 직후 2분은 피하고,
    # 호출은 retries=1(최악 약 10초)로 제한한다. 미루기만 하므로 next_ts는 갱신하지 않는다.
    _sec = now.second
    if _sec >= 50 or _sec < 10 or hms < _shift_hhmm("09:12", _open_shift_sec(today_str)) + ":00":
        return
    _idx_acc_load(today_str)
    a["next_ts"] = time.time() + INDEX_BARS_ACC_INTERVAL_SEC
    max_t = now.strftime("%H%M%S")
    changed = False
    for name, code in (("idx", INTRADAY_INDEX_CODE), ("idx200", SIM_IDX200_CODE)):
        try:
            _idx_acc_merge(name, get_minute_bars_index(kis, code, retries=1), max_t=max_t)
            changed = True
        except Exception as e:
            logger.debug(f"[분봉누적] {name} 조회 실패(다음 주기 재시도): {e}")
    # ⭐ 2026-10-19: 미니선물 분봉 누적(1회 호출·최근 약 100건). 실패해도 지수 누적과 무관하게 다음 주기에 재시도.
    if get_minute_bars_futures is not None:
        try:
            _fb = get_minute_bars_futures(kis, now.strftime("%Y%m%d"), end_hhmmss=max_t, max_calls=1)
            _idx_acc_merge("fut", _fb, max_t=max_t)
            changed = True
        except Exception as e:
            logger.debug(f"[분봉누적] fut 조회 실패(다음 주기 재시도): {e}")
    if changed:
        try:
            _atomic_write_json(_idx_acc_path(today_str),
                               {"date": today_str, "saved_at": hms,
                                "bars": {nm: sorted(a["bars"][nm].values(), key=lambda x: x["t"]) for nm in _BARS_ACC_NAMES}},
                               ensure_ascii=False)
        except Exception as e:
            logger.debug(f"[분봉누적] 파일 저장 실패(메모리 누적은 유지): {e}")


def _collect_minute_bars_after_close(kis) -> None:
    """v5.32: 항목별로 성공분은 유지하고 실패 항목만 재시도한다. 전부 성공하거나 MINUTE_BARS_MAX_TRIES 에 도달해야 완료(종전: 하나라도 성공하면 완료 -> 실패 항목이 영영 빔)."""
    st = _minute_bars_state
    try:
        if get_minute_bars_stock is None:
            return
        now = datetime.now(KST)
        today_str = now.date().isoformat()
        if st["date"] != today_str:
            st.update({"date": today_str, "tries": 0, "next_ts": 0.0, "done": False, "bars": {}})
            _p = _minute_bars_path(today_str)
            if os.path.exists(_p):          # 재시작: err 가 남은 파일은 미완료 - 이미 받은 항목은 유지하고 빈 항목만 이어 받는다
                try:
                    with open(_p, "r", encoding="utf-8") as f:
                        _raw = json.load(f)
                    st["bars"] = {k: v for k, v in (_raw.get("bars") or {}).items() if v}
                    st["done"] = not (_raw.get("err") or {})
                except Exception as e:
                    logger.warning(f"[분봉수집] 기존 파일 읽기 실패 - 새로 수집: {e}")
        if st["done"] or st["tries"] >= MINUTE_BARS_MAX_TRIES or time.time() < st["next_ts"]:
            return
        _after = _shift_hhmm(MINUTE_BARS_AFTER[:5], _open_shift_sec(today_str)) + ":00"   # ⭐ v5.23: 수능일 등 순연일 보정
        if not is_trading_day(now.date()) or now.strftime("%H:%M:%S") < _after:
            return
        _idx_acc_load(today_str)
        st["tries"] += 1
        st["next_ts"] = time.time() + MINUTE_BARS_RETRY_SEC
        errs = {}
        jobs = [("k200", lambda: get_minute_bars_stock(kis, KOSPI200_SYMBOL)),
                ("inv", lambda: get_minute_bars_stock(kis, INVERSE_SYMBOL)),
                ("idx", lambda: _idx_bars_job(kis, "idx", INTRADAY_INDEX_CODE)),
                ("idx200", lambda: _idx_bars_job(kis, "idx200", SIM_IDX200_CODE)),
                ("fut", lambda: _fut_bars_job(kis, now.strftime("%Y%m%d")))]
        for name, fn in jobs:
            if st["bars"].get(name):
                continue                      # 이미 받은 항목은 다시 받지 않는다
            try:
                b = fn()
                if b:
                    st["bars"][name] = b
                else:
                    errs[name] = "empty"
            except Exception as e:
                errs[name] = str(e)[:120]
                logger.warning(f"[분봉수집] {name} 실패: {e}")
        if st["bars"]:
            _atomic_write_json(_minute_bars_path(today_str),
                               {"date": today_str, "saved_at": now.strftime("%H:%M:%S"), "bars": st["bars"], "err": errs},
                               ensure_ascii=False)
        _complete = not errs
        _last_try = st["tries"] >= MINUTE_BARS_MAX_TRIES
        if st["bars"] and (_complete or _last_try):
            st["done"] = True
            try:
                os.remove(_idx_acc_path(today_str))   # 최종 저장 완료 - 장중 누적 임시파일 정리(미완료 동안은 남겨 둔다)
            except OSError:
                pass
        logger.info("[분봉수집] 저장" + ("(완료)" if _complete else f"(일부: 실패 {list(errs)}, 시도 {st['tries']}/{MINUTE_BARS_MAX_TRIES})") + ": "
                    + ", ".join(f"{k}={len(v)}개" for k, v in st["bars"].items()))
        if not st["bars"]:
            logger.warning(f"[분봉수집] 전 항목 실패(시도 {st['tries']}/{MINUTE_BARS_MAX_TRIES}): {errs}")
    except Exception as e:
        logger.warning(f"[분봉수집] 오류(무시): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-14 신규: 실체결 로그(백테스트 가정가 vs 실제 체결 대조용). 주문 1건당 1줄(JSONL).
# 파일: trade_exec_log_YYYY-MM-DD.jsonl
#   sig_t=신호(주문함수 진입) 시각, sub_t=주문 제출 시각, fill_t=체결확인(또는 타임아웃) 시각
#   pre_px=신호 시점 현재가, fill_px=체결가(평균체결가 우선, 없으면 추정), slip_bps=불리한 방향이 +(매수: 체결-신호, 매도: 신호-체결)
TRADE_EXEC_LOG_PREFIX = "trade_exec_log_"


def _log_trade_exec(side: str, symbol: str, label: str, tag: str, qty, pre_px, order, filled: bool,
                    sig_dt: datetime, sub_dt: datetime, result: Optional[dict]) -> None:
    try:
        now = datetime.now(KST)
        _lf = getattr(order, "last_fill_result", None) or {}
        avg = _lf.get("avg_price")
        if not filled:      # 미체결(타임아웃)이면 체결가를 비워 둔다(추정가가 체결가처럼 남는 것 방지)
            fill_px, src = None, "none"
        else:
            try:
                fill_px, src = (float(str(avg).replace(",", "")), "avg") if avg else (((result or {}).get("price")), "est")
            except (TypeError, ValueError):
                fill_px, src = ((result or {}).get("price")), "est"
        slip = None
        if fill_px and pre_px:
            d = (fill_px - pre_px) if side == "buy" else (pre_px - fill_px)
            slip = round(d / pre_px * 10000, 2)
        rec = {"sig_t": sig_dt.strftime("%H:%M:%S.%f")[:-3], "sub_t": sub_dt.strftime("%H:%M:%S.%f")[:-3],
               "fill_t": now.strftime("%H:%M:%S.%f")[:-3],
               "fill_sec": round((now - sub_dt).total_seconds(), 2),
               "side": side, "sym": symbol, "label": label, "tag": tag, "qty": qty,
               "odno": getattr(order, "odno", None), "filled": bool(filled),
               "filled_qty": _lf.get("filled_qty"), "pre_px": pre_px, "fill_px": fill_px, "px_src": src,
               "slip_bps": slip, "mode": _ledger_mode()}      # v5.22: dry/live-vts/real 구분(백테스트 장부가 실계좌만 쓰도록)
        path = os.path.join(DAY_DIR,
                            f"{TRADE_EXEC_LOG_PREFIX}{now.date().isoformat()}.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception as e:
        logger.debug(f"[체결로그] 기록 실패(무시): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-09-21 신규: 투자주체별(개인/외국인/기관) 독립 포지션 원장 + 수익 계산
# 세 전략이 같은 계좌·같은 종목(KODEX200/인버스)을 쓰므로, "누가 얼마나 들고 있는지"를
# strategy_ledger.json에 따로 기록한다. 각 전략은 자기 원장 수량만 매도하고(sell_all(max_qty=...)),
# 체결(확인)된 주문만 원장에 반영한다. 평균단가법으로 실현손익을 계산하며(수수료/세금 제외),
# 평가손익은 최근 현재가로 계산한다. 당일 청산(15:25)이 원칙이므로 원장은 날짜가 바뀌면 초기화된다.
# ---------------------------------------------------------------
STRATEGY_LEDGER_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "strategy_ledger.json"
)
VIRTUAL_LEDGER_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "strategy_ledger_virtual.json"
)


def _ledger_path() -> str:
    return VIRTUAL_LEDGER_FILE if _virt_on() else STRATEGY_LEDGER_FILE
DASHBOARD_STRATEGY_SUMMARY_URL = DASHBOARD_BASE_URL + "/api/strategy_summary"

# ⭐ 2026-09-21 신규 튜닝 상수(전략별 위험관리)
# ⭐ 2026-09-23 변경: 0.015% → 0.0037%(실제 적용 거래수수료율로 수정)
TRADE_FEE_RATE = 0.000037         # 편도 수수료율(0.0037%). ETF는 매도 거래세 없음. 0이면 수수료 미반영
# ⭐ 2026-09-22 변경: 순매수 "금액(원)" 기준 최소 변화량(과거엔 "수량" 기준이었다).
# |현재-기준| 이 이 값 미만이면 신호로 보지 않고 기준값도 유지한다(0=종전과 동일, 1원이라도 변하면 신호).
STRATEGY_MIN_CHANGE_AMT = {k: 0 for k in STRATEGY_KEYS}
# 전략별 당일 손실한도(개별/다수결/2개조합/유사도/지수반등 공통)는 대시보드 "일일 손실한도"(수기 입력, loss_limit_strategy_krw)로 설정한다. 기본 0=미사용. _loss_limit_strategy() 참조.
CHECK_FAIL_ALERT_COUNT = 3         # 조회가 연속 이 횟수 실패하면 알림 1회
INTRADAY_FILL_TIMEOUT_SEC = 60     # 장중 전략 주문의 체결 대기(초). 넘으면 '미확정 주문'으로 원장에 남겨 이후 체크에서 정산
PENDING_MAX_AGE_SEC = 900          # 미확정 주문을 이 시간(초)까지 추적, 넘으면 알림 후 포기(수동 확인)
LIQ_RESUBMIT_AFTER_SEC = 420       # 15:25 청산 주문이 이 시간(초) 지나도 미체결이면 잔고 확인 후 재제출
# ⭐ 2026-10-31: 15:25~15:30 은 종가 동시호가라 시장가 매도는 15:30 단일가에서야 체결된다. 종목마다 180초(FILL_CHECK_TIMEOUT_SEC)를
#   기다리면 인버스 청산 확인 대기 때문에 KODEX200 매도 주문이 15:28 로 3분 밀린다(2026-10-27 실제 발생).
#   그래서 청산 주문은 제출 직후 이 시간(초)만 체결을 확인하고, 못 찾으면 바로 다음 종목 주문을 낸다.
#   미체결 주문은 기존대로 ledger["liq"] 에 기록돼 다음 루프(FINAL_LIQ_RETRY_SEC)에서 체결/평균가를 확인한다(재제출 안 함).
LIQ_FILL_WAIT_SEC = 10
INTRADAY_LIQ_RETRY_END_TIME = "15:40"   # 청산 재시도/체결확인 상한(HH:MM). 이후엔 재시도 없이 미청산 잔고가 있으면 알림만 1회
LIQUIDATE_LEDGER_ONLY = False      # True면 15:25 청산이 "원장에 기록된 수량"만 판다(봇 외 보유분 보존). False=종전대로 계좌 전체
_liq_giveup_alerted = set()
def _env_int(name: str, default: int = 0) -> int:
    try:
        return int(str(os.environ.get(name, default)).replace(",", "").strip() or default)
    except Exception:
        return default


# ⭐ 2026-10-31: 환경변수 MAX_TOTAL_POSITION_KRW 로 코드 수정 없이 설정할 수 있다(예: export MAX_TOTAL_POSITION_KRW=5000000).
#   환경변수가 없으면 아래 기본값(0=미사용)을 쓴다. 한도 검사는 _clamp_buy_qty 가 매수 직전에 한다(가상매매엔 적용 안 함).
MAX_TOTAL_POSITION_KRW = _env_int("MAX_TOTAL_POSITION_KRW", 0)   # 전 전략 합계 최대 보유금액(원). 넘지 않게 매수 수량을 줄인다. 0=미사용
_liq_price_hint = {}               # 15:25 청산 미확인 시 제출 당시 가격(재시도 정산용 마지막 보루)
_fail_streak = 0
_loss_alerted = set()
_recon_alerted = set()
_warnings = {}                     # 대시보드 수익현황 카드에 띄울 경고(코드→문구)


def _set_warning(code: str, text: Optional[str]) -> None:
    if text:
        _warnings[code] = text
    else:
        _warnings.pop(code, None)


def _ledger_mode() -> str:
    return f"{'dry' if DRY_RUN else 'live'}-{'vts' if USE_VIRTUAL else 'real'}"


_last_prices = {"kospi200": None, "inverse": None}   # 평가손익 계산용 최근 가격(메모리)


def _new_ledger_strategy() -> dict:
    return {"kospi200": {"qty": 0, "cost": 0.0}, "inverse": {"qty": 0, "cost": 0.0},
            "realized": 0.0, "realized_n": 0.0, "trades": 0, "wins": 0, "losses": 0, "orders": 0}   # realized_n = 표준수량(VIRTUAL_TRADE_QTY x qty_mult) 환산 실현손익(통계용)


def _new_ledger(today_str: str) -> dict:
    # ⭐ 2026-09-22: 개인/외국인/기관 + 합의(CONSENSUS_KEY)까지 모두 포함(ALL_LEDGER_KEYS).
    # 어느 모드로 매매하든 그 모드가 산 포지션은 원장에 남아야 원장대조/평가손익이 맞는다.
    return {"date": today_str, "mode": _ledger_mode(), "pending": [], "liq": {},
            "strategies": {k: _new_ledger_strategy() for k in ALL_LEDGER_KEYS}}


_stale_ledger_warned = set()


def _warn_stale_ledger(raw, today_str: str) -> None:
    """전일(이전 날짜) 원장에 청산 안 된 수량이 남은 채 날짜가 바뀌면, 원장은 빈 상태로 시작해 그 보유가 추적에서 사라진다.
    조용히 사라지지 않도록 이전 날짜당 1회 경고/알림만 남긴다(실거래 원장에 한함, 원장 내용은 바꾸지 않는다)."""
    try:
        if _virt_on() or DRY_RUN or not isinstance(raw, dict):
            return
        d = raw.get("date")
        if not d or d == today_str or d in _stale_ledger_warned:
            return
        left = 0
        for v in (raw.get("strategies") or {}).values():
            if isinstance(v, dict):
                for sk in ("kospi200", "inverse"):
                    left += int((v.get(sk) or {}).get("qty", 0) or 0)
        if left > 0:
            _stale_ledger_warned.add(d)
            msg = f"{d} 원장에 미청산 {left}주가 남은 채 날짜가 바뀜 - 원장은 빈 상태로 시작(계좌 잔고 수동 확인 필요)"
            logger.error(f"[원장] {msg}")
            notify_alert("warning", msg)
    except Exception as e:
        logger.debug(f"[원장] 전일 잔여 점검 실패(무시): {e}")


_ledger_corrupt_seen = set()          # ⭐ v5.25: 이미 백업한 손상 원장 지문(mtime_ns, size) - 같은 파일을 매 틱 백업하지 않는다
_ledger_save_fail_streak = 0
LEDGER_SAVE_FAIL_ALERT = 3            # 원장 저장이 연속 이 횟수 실패하면 알림 1회(성공하면 초기화)


_ledger_broken_day = None


def _ledger_broken() -> bool:
    """오늘 실전 원장이 손상된 적이 있으면 True(대시보드 '원장 리셋' 전까지 신규 매수 차단, 재시작해도 유지)."""
    today = datetime.now(KST).strftime("%Y%m%d")
    if _ledger_broken_day == today:
        return True
    import glob
    return any(not p.endswith(".ack") for p in glob.glob(glob.escape(STRATEGY_LEDGER_FILE) + f".corrupt-{today}-*"))


def _ledger_broken_ack() -> None:
    global _ledger_broken_day
    import glob
    _ledger_broken_day = None
    for p in glob.glob(glob.escape(STRATEGY_LEDGER_FILE) + ".corrupt-*"):
        if not p.endswith(".ack"):
            os.replace(p, p + ".ack")


def _ledger_load_failed(e: Exception) -> None:
    """⭐ v5.25: 원장 읽기/파싱 실패 - 다음 저장이 실제 파일을 덮어쓰기 전에 원본을 .corrupt-타임스탬프로 복사해 두고 알린다."""
    path = _ledger_path()
    try:
        st = os.stat(path)
        sig = (st.st_mtime_ns, st.st_size)
    except OSError:
        sig = None
    if sig is not None and sig in _ledger_corrupt_seen:
        return
    if path == STRATEGY_LEDGER_FILE:
        global _ledger_broken_day
        _ledger_broken_day = datetime.now(KST).strftime("%Y%m%d")
    backup = None
    if sig is not None:
        _ledger_corrupt_seen.add(sig)
        try:
            import shutil
            backup = f"{path}.corrupt-{datetime.now(KST).strftime('%Y%m%d-%H%M%S')}"
            shutil.copy2(path, backup)
        except Exception as be:
            logger.warning(f"[원장] 손상 원장 백업 실패: {be}")
            backup = None
    logger.error(f"[원장] 읽기/복원 실패({e}) - 원본 백업: {backup or '실패/없음'}")
    notify_alert("error", f"원장 파일을 읽지 못했습니다({str(e)[:80]}) - 신규 매수 차단, 계좌 잔고 확인 후 '원장 리셋'"
                          + (f" (원본 백업: {os.path.basename(backup)})" if backup else ""))


def _load_strategy_ledger(today_str: Optional[str] = None, strict: bool = False) -> dict:
    """⭐ v5.25: strict=True 이면 읽기/파싱 실패 시 빈 원장으로 대체하지 않고 예외를 전파한다(\"원장 없음\"으로 단정하면 안 되는 점검용)."""
    today_str = today_str or datetime.now(KST).date().isoformat()
    ledger = _new_ledger(today_str)
    try:
        if os.path.exists(_ledger_path()):
            with open(_ledger_path(), "r", encoding="utf-8") as f:
                raw = json.load(f)
            _warn_stale_ledger(raw, today_str)
            if raw.get("date") == today_str and raw.get("mode") not in (None, _ledger_mode()):
                logger.warning(f"[원장] 저장된 모드({raw.get('mode')})가 현재({_ledger_mode()})와 달라 원장을 초기화합니다")
                try:      # v5.28: 다음 저장이 실전 원장을 덮어쓰기 전에 원본 보존(같은 파일은 1회)
                    _sig = (_ledger_path(), os.stat(_ledger_path()).st_mtime_ns)
                    if _sig not in _ledger_corrupt_seen:
                        _ledger_corrupt_seen.add(_sig)
                        import shutil
                        shutil.copy2(_ledger_path(), f"{_ledger_path()}.modechg-{datetime.now(KST).strftime('%Y%m%d-%H%M%S')}")
                except Exception as _be:
                    logger.warning(f"[원장] 모드 불일치 원장 백업 실패: {_be}")
            elif raw.get("date") == today_str and isinstance(raw.get("strategies"), dict):
                for k in ALL_LEDGER_KEYS:
                    src = raw["strategies"].get(k)
                    if isinstance(src, dict):
                        dst = ledger["strategies"][k]
                        for sk in ("kospi200", "inverse"):
                            if isinstance(src.get(sk), dict):
                                dst[sk] = {"qty": int(src[sk].get("qty", 0) or 0),
                                           "cost": float(src[sk].get("cost", 0.0) or 0.0)}
                        for nk in ("realized",):
                            dst[nk] = float(src.get(nk, 0.0) or 0.0)
                        _rn = src.get("realized_n")                      # ⭐ 표준수량 환산 실현손익(옛 원장엔 없음 → realized 와 같게 시작)
                        dst["realized_n"] = float(_rn) if _rn is not None else dst["realized"]
                        for nk in ("trades", "wins", "losses", "orders"):
                            dst[nk] = int(src.get(nk, 0) or 0)
                if isinstance(raw.get("pending"), list):
                    ledger["pending"] = [x for x in raw["pending"] if isinstance(x, dict) and x.get("odno")]
                if isinstance(raw.get("liq"), dict):
                    ledger["liq"] = {k: v for k, v in raw["liq"].items() if isinstance(v, dict) and v.get("odno")}
    except Exception as e:
        logger.warning(f"[원장] 복원 실패: {e}")
        _ledger_load_failed(e)
        if strict:
            raise
    return ledger


def _save_strategy_ledger(ledger: dict) -> bool:
    """⭐ v5.25: 저장 성공 여부를 돌려준다. 실패해도 매매는 계속하지만(메모리 원장은 유효), 재시작하면 옛 원장이 복원돼
    중복 진입/잔량 오판이 생길 수 있으므로 연속 실패 시 알린다."""
    global _ledger_save_fail_streak
    try:
        _atomic_write_json(_ledger_path(), ledger, fsync=True, ensure_ascii=False)
        if _ledger_save_fail_streak >= LEDGER_SAVE_FAIL_ALERT:
            notify_alert("warning", "원장 저장이 정상화되었습니다")
        _ledger_save_fail_streak = 0
        return True
    except Exception as e:
        _ledger_save_fail_streak += 1
        logger.error(f"[원장] 저장 실패({_ledger_save_fail_streak}회 연속) - 이 상태로 재시작하면 옛 원장이 복원됩니다: {e}")
        if _ledger_save_fail_streak == LEDGER_SAVE_FAIL_ALERT:
            notify_alert("error", f"원장 저장이 {_ledger_save_fail_streak}회 연속 실패({str(e)[:80]}) - 디스크/권한 확인, 재시작 전 계좌 잔고 대조 필요")
        return False


def _std_target_qty(key: str, sym_key: str) -> int:
    """⭐ 통계 표준수량: 가상(측정만) 고정수량 VIRTUAL_TRADE_QTY x 전략 qty_mult(분산 전략은 1/3). 상승일/하락일 수익 등 통계가
    실거래 수량과 무관하게 같은 기준(KODEX200 3주 / 인버스 300주 등)으로 쌓이게 한다. 0 이면 환산하지 않는다(실제 수량 그대로)."""
    sym = KOSPI200_SYMBOL if sym_key == "kospi200" else INVERSE_SYMBOL
    base = int(get_virtual_qty(sym) or TRADE_QTY_FALLBACK.get(sym) or 0)      # 금액 방식이면 그날 기준가로 계산한 수량(하루 동안 고정)
    if base <= 0:
        return 0
    mult = float((V_VARIANTS.get(key) or {}).get("qty_mult") or 1)
    return _scaled_qty(base, mult)


def _unreal_n(key: str, st: dict, prices: dict) -> float:
    """표준수량으로 환산한 평가손익(보유 수량 대비 표준수량 비율)."""
    tot = 0.0
    for sk in ("kospi200", "inverse"):
        pos = st[sk]
        u = _position_unrealized(pos, prices.get(sk))
        tq = _std_target_qty(key, sk)
        tot += u * (tq / pos["qty"]) if (pos["qty"] > 0 and tq > 0) else u
    return tot


def _ledger_buy(ledger: dict, key: str, sym_key: str, qty: int, price: float) -> None:
    st = ledger["strategies"][key]
    pos = st[sym_key]
    _was_flat = pos["qty"] <= 0
    pos["qty"] += qty
    pos["cost"] += qty * price * (1 + TRADE_FEE_RATE)   # 매수 수수료를 원가에 포함
    st["orders"] += 1
    if _was_flat and qty > 0:
        _risk_note_entry(key, sym_key)              # ⭐ 2026-11-11: 진입 후 최소 보유 판정용 진입 시각(위험관리) / ⭐ 2026-11-24: 매수(진입) 횟수 기록


def _ledger_sell(ledger: dict, key: str, sym_key: str, qty: int, price: float) -> float:
    """평균단가법 실현손익. 보유(원장) 수량을 넘는 매도는 보유분까지만 인정한다."""
    st = ledger["strategies"][key]
    pos = st[sym_key]
    q = min(int(qty), pos["qty"])
    if int(qty) > pos["qty"]:
        logger.warning(f"[원장] {STRATEGY_NAME.get(key, key)} {sym_key} 매도 {int(qty)}주가 원장 보유 {pos['qty']}주를 초과 - "
                       f"초과 {int(qty) - pos['qty']}주는 원장에 반영하지 않음(원장/계좌 불일치 가능)")
    if q <= 0:
        return 0.0
    avg = pos["cost"] / pos["qty"]
    realized = price * q * (1 - TRADE_FEE_RATE) - avg * q   # 매도 수수료 차감
    _q0 = pos["qty"]                                        # 매도 전 보유 수량(표준수량 환산 비율의 분모)
    _tq = _std_target_qty(key, sym_key)
    _rn = st.get("realized_n")
    st["realized_n"] = float(st["realized"] if _rn is None else _rn) + (realized * _tq / _q0 if (_tq > 0 and _q0 > 0) else realized)
    pos["cost"] -= avg * q
    pos["qty"] -= q
    if pos["qty"] <= 0:
        pos["qty"] = 0
        pos["cost"] = 0.0
    st["realized"] += realized
    st["trades"] += 1
    st["orders"] += 1
    if realized > 0:
        st["wins"] += 1
    elif realized < 0:
        st["losses"] += 1
    if realized < 0:
        _risk_note_loss_exit(key, sym_key)          # ⭐ 2026-11-11: 손실 청산 후 같은 방향 재진입금지(위험관리)
    _risk_note_sell(key, sym_key, realized, pos["qty"] <= 0, avg * q)      # ⭐ 2026-11-11: 연속 손실 청산 집계(위험관리)
    return realized


def _ledger_drop(ledger: dict, key: str, sym_key: str, qty: Optional[int] = None) -> None:
    """원장에는 있는데 계좌에는 없는 잔여 수량(수동 매도 등)을 손익 없이 정리한다.
    qty를 주면 그 수량만(평균단가 비례) 정리한다."""
    pos = ledger["strategies"][key][sym_key]
    if qty is None or qty >= pos["qty"]:
        pos["qty"] = 0
        pos["cost"] = 0.0
        return
    if qty > 0 and pos["qty"] > 0:
        avg = pos["cost"] / pos["qty"]
        pos["qty"] -= qty
        pos["cost"] -= avg * qty


_unsure_sells = {}            # (일자, 전략, 종목) -> {"qty", "free", "ts"} 접수 여부 불명 매도(파일에도 저장)
_sell_free = {}               # (전략, 종목) -> 직전 주문 전의 (계좌 보유 - 다른 전략 원장분). 판정 불가면 None
_sell_guard_alerted = set()
_unsure_loaded = False
SELL_UNSURE_RETRY_SEC = 120   # 이 시간이 지나도 잔고가 그대로이고 미체결 주문이 없으면 다시 매도
UNSURE_SELLS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unsure_sells_state.json")


def _unsure_save() -> None:
    try:
        _atomic_write_json(UNSURE_SELLS_FILE, {"|".join(k): v for k, v in _unsure_sells.items()},
                           fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[매도방어] 접수 불명 매도 저장 실패(메모리 기록은 유지): {e}")


def _unsure_load_once() -> None:
    global _unsure_loaded
    if _unsure_loaded:
        return
    _unsure_loaded = True
    try:
        if not os.path.exists(UNSURE_SELLS_FILE):
            return
        with open(UNSURE_SELLS_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        today = datetime.now(KST).date().isoformat()
        for text, rec in (raw or {}).items():
            ukey = tuple(text.split("|"))
            if len(ukey) == 3 and ukey[0] == today and isinstance(rec, dict):
                _unsure_sells.setdefault(ukey, rec)
    except Exception as e:
        logger.warning(f"[매도방어] 접수 불명 매도 복원 실패: {e}")
        notify_alert("error", "접수 불명 매도 기록을 읽지 못했습니다 - 계좌 잔고·주문내역 확인 필요")


def _unsure_key(key: str, sym_key: str) -> tuple:
    return (datetime.now(KST).date().isoformat(), key, sym_key)


def _mark_unsure_sell(key: str, sym_key: str, qty: int) -> None:
    _unsure_load_once()
    _unsure_sells[_unsure_key(key, sym_key)] = {"qty": int(qty), "free": _sell_free.get((key, sym_key)),
                                                "ts": time.time()}
    _unsure_save()


def _resolve_unsure_sells(kis) -> None:
    """접수 여부 불명 매도를 계좌 잔고로 판정한다. 줄었으면 체결로 원장에 반영하고,
    SELL_UNSURE_RETRY_SEC 뒤에도 그대로이며 미체결 주문이 없으면 기록을 지워 다시 팔 수 있게 한다."""
    if DRY_RUN or _virt_on():
        return
    _unsure_load_once()
    today = datetime.now(KST).date().isoformat()
    for ukey, rec in list(_unsure_sells.items()):
        day, key, sym_key = ukey
        if day != today:
            _unsure_sells.pop(ukey, None)
            continue
        symbol = KOSPI200_SYMBOL if sym_key == "kospi200" else INVERSE_SYMBOL
        try:
            ledger = _load_strategy_ledger(strict=True)
            own = int(ledger["strategies"][key][sym_key]["qty"])
            sold = 0
            if own > 0:
                if any(p.get("sym_key") == sym_key for p in ledger.get("pending") or []):
                    continue
                if _ambig_unresolved(symbol):
                    continue
                acct = get_holding_qty(kis, symbol, force=True)
                want = min(int(rec["qty"]), own)
                if acct <= 0:
                    sold = want
                elif rec.get("free") is None:
                    continue                      # 기준 잔고를 몰라 자동 판정하지 않는다
                else:
                    others = sum(int(ledger["strategies"][k][sym_key]["qty"]) for k in ALL_LEDGER_KEYS if k != key)
                    sold = max(0, min(want, int(rec["free"]) - (acct - others)))
                if sold < want:
                    if time.time() - float(rec.get("ts") or 0) < SELL_UNSURE_RETRY_SEC:
                        continue
                    if get_sellable_qty(kis, symbol) < acct:
                        continue                  # 미체결 주문이 남아 있을 수 있다
                if sold > 0:
                    price = _virtual_price(kis, symbol)      # 현재가(실패하면 마지막 가격) - 실제 체결가는 모른다
                    if price:
                        _ledger_sell(ledger, key, sym_key, sold, price)
                    else:
                        _ledger_drop(ledger, key, sym_key, sold)
                    if not _save_strategy_ledger(ledger):
                        continue
                msg = (f"{STRATEGY_NAME.get(key, key)} {symbol} 접수 불명 매도 판정: 잔고 기준 {sold}주 체결"
                       + ("(손익은 추정가)" if sold else " - 다시 매도할 수 있습니다"))
                logger.warning(f"[매도방어] {msg}")
                notify_alert("warning", msg)
            _unsure_sells.pop(ukey, None)
            _unsure_save()
        except Exception as e:
            logger.warning(f"[매도방어] {symbol} 접수 불명 매도 판정 실패(다음에 재시도): {e}")


def _sell_guard(kis, key: str, sym_key: str, symbol: str, qty: int, settle: bool = True) -> tuple:
    """(지금 주문해도 되는 수량, 아직 팔아야 하는 수량). 같은 전략의 미확정 매도가 있거나
    계좌 보유 - 다른 전략 원장분이 모자라면 다른 전략의 보유분을 팔지 않는다."""
    qty = int(qty)
    if DRY_RUN or _virt_on():
        return qty, qty

    def pending(led):
        return any(p.get("key") == key and p.get("sym_key") == sym_key and p.get("side") == "sell"
                   for p in led.get("pending") or [])
    try:
        ledger = _load_strategy_ledger(strict=True)
        if pending(ledger):
            if settle:
                _settle_pending_orders(kis)
                ledger = _load_strategy_ledger(strict=True)
            if pending(ledger):
                logger.warning(f"[{STRATEGY_NAME.get(key, key)}] {symbol} 미확정 매도 있음 - 추가 매도 안 함")
                return 0, qty
        _unsure_load_once()
        ukey = _unsure_key(key, sym_key)
        if ukey in _unsure_sells:
            if settle:
                before = int(ledger["strategies"][key][sym_key]["qty"])
                _resolve_unsure_sells(kis)
                ledger = _load_strategy_ledger(strict=True)
                qty = max(0, qty - (before - int(ledger["strategies"][key][sym_key]["qty"])))   # 체결로 판정된 만큼 뺀다
            if ukey in _unsure_sells:
                logger.warning(f"[{STRATEGY_NAME.get(key, key)}] {symbol} 접수 여부 불명 매도 확인 중 - 추가 매도 안 함")
                return 0, qty
        need = min(qty, int(ledger["strategies"][key][sym_key]["qty"]))
        if need <= 0:
            return 0, 0
        acct = get_holding_qty(kis, symbol, force=True)
        _sell_free[(key, sym_key)] = None
        if acct <= 0:
            return need, need          # sell_all 이 '보유 없음'으로 처리(주문 없음)
        others = 0
        for k in ALL_LEDGER_KEYS:
            if k == key:
                continue
            unrecorded = sum(int(p.get("qty") or 0) - int(p.get("recorded") or 0)
                             for p in ledger.get("pending") or []
                             if p.get("key") == k and p.get("sym_key") == sym_key and p.get("side") == "sell")
            others += max(0, int(ledger["strategies"][k][sym_key]["qty"]) - unrecorded
                          - int((_unsure_sells.get(_unsure_key(k, sym_key)) or {}).get("qty") or 0))
        busy = _ambig_unresolved(symbol)
        busy = busy or any(p.get("sym_key") == sym_key for p in ledger.get("pending") or []) \
            or any(u[2] == sym_key for u in _unsure_sells)
        _sell_free[(key, sym_key)] = None if busy else acct - others     # 접수 불명 판정의 기준값
        free = max(0, acct - others)
        if free >= need:
            return need, need
        sig = _unsure_key(key, sym_key) + (acct, others, need)
        if sig not in _sell_guard_alerted:
            _sell_guard_alerted.add(sig)
            msg = (f"{STRATEGY_NAME.get(key, key)} {symbol} 매도 {need}주 중 {free}주만 가능"
                   f"(계좌 {acct}주, 다른 전략 {others}주) - 잔고·주문내역 확인 필요")
            logger.error(f"[매도방어] {msg}")
            notify_alert("error", msg)
        return free, need
    except Exception as e:
        logger.warning(f"[매도방어] {symbol} 확인 실패 - 이번 매도 보류: {e}")
        return 0, qty


def _ledger_record_fill(ledger: dict, key: str, sym_key: str, side: str, res: dict) -> bool:
    """체결 확인된 주문 결과(res)를 원장에 반영한다. 반영했으면 True."""
    if not res or not res.get("filled") or int(res.get("qty") or 0) <= 0:
        return False
    price = res.get("price") or _last_prices.get(sym_key)
    if not price or price <= 0:
        logger.error(f"[원장] {STRATEGY_NAME.get(key, key)} {sym_key} {side} 체결가를 알 수 없어 원장 미반영")
        notify_alert("error", f"{STRATEGY_NAME.get(key, key)} {sym_key} {side} {int(res.get('qty') or 0)}주 체결됐으나 체결가를 몰라 원장 미반영 - 원장 대조 후 필요 시 대시보드 '원장 리셋'")
        return False
    _last_prices[sym_key] = price
    qty = int(res["qty"])
    if side == "buy":
        _ledger_buy(ledger, key, sym_key, qty, price)
    else:
        _ledger_sell(ledger, key, sym_key, qty, price)
        if _unsure_sells.pop(_unsure_key(key, sym_key), None) is not None:
            _unsure_save()
    return True


def _position_unrealized(pos: dict, px) -> float:
    if pos["qty"] > 0 and px:
        return px * pos["qty"] * (1 - TRADE_FEE_RATE) - pos["cost"]
    return 0.0


def _strategy_pnl(ledger: dict, key: str) -> float:
    st = ledger["strategies"][key]
    return st["realized"] + sum(_position_unrealized(st[sk], _last_prices.get(sk)) for sk in ("kospi200", "inverse"))


def _ensure_last_prices(kis) -> None:
    """재시작 직후 _last_prices가 비어 평가손익이 0으로 나오는 문제 방지: 원장에 보유가 있는데 가격이 없으면 조회한다."""
    try:
        ledger = _load_strategy_ledger()
        for sym_key, symbol in (("kospi200", KOSPI200_SYMBOL), ("inverse", INVERSE_SYMBOL)):
            if _last_prices.get(sym_key):
                continue
            if not any(ledger["strategies"][k][sym_key]["qty"] > 0 for k in ALL_LEDGER_KEYS):
                continue
            out = (_get_price_quick(kis, symbol).get("output", {}) or {})
            px = float(out.get("stck_prpr", 0)) or None
            if px:
                _last_prices[sym_key] = px
    except Exception as e:
        logger.debug(f"[원장] 현재가 초기화 실패(무시): {e}")


def _has_real_activity(ledger: dict, key: str) -> bool:
    st = ledger["strategies"][key]
    return (st["kospi200"]["qty"] > 0 or st["inverse"]["qty"] > 0 or st["trades"] > 0
            or st["orders"] > 0 or st["realized"] != 0)


def _build_strategy_summary(prices: Optional[dict] = None) -> dict:
    """대시보드 "투자주체별 매매 수익현황"용 요약. KIS 호출 없이 원장 + 최근 가격만 쓴다."""
    prices = {**_last_prices, **{k: v for k, v in (prices or {}).items() if v}}
    with _virtual_ctx(False):
        ledger = _load_strategy_ledger()
    with _virtual_ctx(True):
        vledger = _load_strategy_ledger()
    cfg = get_strategy_settings()
    rows = []
    total = {"realized": 0.0, "unrealized": 0.0, "kospi200_qty": 0, "inverse_qty": 0,
             "trades": 0, "wins": 0, "losses": 0}
    modes = cfg.get("modes") or []
    for key in ALL_LEDGER_KEYS:
        st = ledger["strategies"][key]
        unreal = 0.0
        for sym_key in ("kospi200", "inverse"):
            unreal += _position_unrealized(st[sym_key], prices.get(sym_key))
        if key == CONSENSUS_KEY:
            # ⭐ 2026-09-22: 다수결 전략은 개별 전략과 enabled/direction 소스가 다르다
            # (선택 목록이 아니라 "매매 방식" 라디오가 consensus일 때만 실제 매매).
            enabled = (STRATEGY_MODE_CONSENSUS in modes)
            direction = cfg["consensus_direction"]
            name = STRATEGY_NAME[key]
        elif key == PAIR_KEY:
            # ⭐ 2026-09-23: 2개 조합 전략도 마찬가지로 "매매 방식" 라디오가 pair일 때만
            # 실제 매매하며, 이름에 지금 선택된 조합(예: 개인+기관)을 붙여 표시한다.
            enabled = (STRATEGY_MODE_PAIR in modes)
            direction = cfg["pair_direction"]
            pk = cfg.get("pair_keys") or list(PAIR_KEYS_DEFAULT)
            name = f"{STRATEGY_NAME[key]}({'+'.join(STRATEGY_NAME[k] for k in pk)})"
        elif key == SIMILARITY_KEY:
            # ⭐ 2026-09-23 신규: 유사도 최고(자동) 전략도 "매매 방식" 라디오가 similarity일 때만
            # 실제 매매하며, 이름에 "지금" 유사도가 가장 높은 주체를 붙여 표시한다(체크마다 바뀔 수 있음).
            enabled = (STRATEGY_MODE_SIMILARITY in modes)
            direction = cfg["similarity_direction"]
            top_key = _select_similarity_top_key(
                _latest_similarity_pct(),
                cfg.get("similarity_top_threshold", cfg.get("similarity_leader_threshold", SIMILARITY_LEADER_THRESHOLD_DEFAULT)))
            name = f"{STRATEGY_NAME[key]}({STRATEGY_NAME[top_key] if top_key else '데이터부족'})"
        elif key == IDX_MOMENTUM_KEY:
            # ⭐ 2026-09-26 신규: "전략5(지수반등)"는 매매 방식(mode) 라디오와 무관하게
            # idx_momentum_enabled 스위치로만 켜고 끈다(다른 방식과 항상 병행 가능).
            enabled = bool(cfg.get("idx_momentum_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == B8B_KEY:
            # ⭐ 2026-10-11 신규: B8b도 매매 방식 라디오와 무관하게 b8b_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("b8b_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == A10B_KEY:
            # ⭐ 2026-10-11 신규: A10b도 mode == "a10b"에서 파생된 a10b_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("a10b_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == S4_KEY:
            # ⭐ 2026-10-18 신규: S4도 mode == "s4"에서 파생된 s4_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("s4_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == A8_KEY:
            # ⭐ 2026-10-21 신규: A8도 mode == "a8"에서 파생된 a8_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("a8_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == AMOM_KEY:
            # ⭐ 2026-12-12 신규: A 모멘텀 전환도 mode == "amom" 에서 파생된 amom_enabled 로만 켜고 끈다.
            enabled = bool(cfg.get("amom_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == A7A_KEY:
            # ⭐ 2026-10-21 신규: A7a도 mode == "a7a"에서 파생된 a7a_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("a7a_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key in S15_LEG_KEYS:
            # ⭐ 2026-12-09 신규: 조합4개 4개 레그는 mode == "s15"에서 파생된 s15_enabled 로만 켜고 끈다.
            enabled = bool(cfg.get("s15_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key in V_VARIANTS:
            # ⭐ 2026-10-24 신규: V(H9/H11) + 신규 7종(S4p/S6/A2/A4/A7b/A8n/A8p)도 mode == 키에서 파생된 <키>_enabled로만 켜고 끈다.
            enabled = bool(cfg.get(f"{key}_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == XADD_KEY:
            # ⭐ 2026-12-05 신규: 추가전략은 대시보드 검증 옵션의 xadd.mode 가 "live" 일 때만 실매매(그 외 가상/꺼짐).
            enabled = (_verify_options().get("xadd") or {}).get("mode") == "live"
            direction = "follow"
            name = STRATEGY_NAME[key]
        elif key == S5U_KEY:
            # ⭐ 2026-10-18 신규: S5U도 mode == "s5u"에서 파생된 s5u_enabled로만 켜고 끈다.
            enabled = bool(cfg.get("s5u_enabled"))
            direction = "follow"
            name = STRATEGY_NAME[key]
        else:
            enabled = (STRATEGY_MODE_INDIVIDUAL in modes and key in cfg["enabled"])
            direction = cfg["directions"][key]
            name = STRATEGY_NAME[key]
        # ⭐ 2026-10-12: 매매 미적용(측정만) 전략은 가상매매 원장 값을 보여주고 종합에서는 제외한다.
        virtual = (not enabled) and not _has_real_activity(ledger, key)
        if virtual:
            st = vledger["strategies"][key]
            unreal = sum(_position_unrealized(st[sk], prices.get(sk)) for sk in ("kospi200", "inverse"))
        row = {
            "key": key, "name": name, "virtual": virtual,
            "enabled": enabled, "direction": direction,
            "kospi200_qty": st["kospi200"]["qty"], "inverse_qty": st["inverse"]["qty"],
            "realized": round(st["realized"]), "unrealized": round(unreal),
            "total": round(st["realized"] + unreal),
            "total_n": round(float(st["realized"] if st.get("realized_n") is None else st["realized_n"]) + _unreal_n(key, st, prices)),   # 표준수량 환산 총손익(통계 저장용)
            "trades": st["trades"], "wins": st["wins"], "losses": st["losses"], "orders": st["orders"],
        }
        rows.append(row)
        if virtual:
            continue
        total["realized"] += st["realized"]
        total["unrealized"] += unreal
        total["kospi200_qty"] += st["kospi200"]["qty"]
        total["inverse_qty"] += st["inverse"]["qty"]
        total["trades"] += st["trades"]
        total["wins"] += st["wins"]
        total["losses"] += st["losses"]
    _s15_legs = [r for r in rows if r["key"] in S15_LEG_KEYS]
    if _s15_legs:         # ⭐ 2026-12-09: 조합4개 합산 행(4개 레그 합) - 표시 전용. 종합(total)은 레그가 이미 반영하므로 여기서는 더하지 않는다.
        rows.append({
            "key": S15_SUM_KEY, "name": STRATEGY_NAME[S15_SUM_KEY], "virtual": all(r["virtual"] for r in _s15_legs),
            "enabled": bool(cfg.get("s15_enabled")), "direction": "follow",
            "kospi200_qty": sum(r["kospi200_qty"] for r in _s15_legs), "inverse_qty": sum(r["inverse_qty"] for r in _s15_legs),
            "realized": sum(r["realized"] for r in _s15_legs), "unrealized": sum(r["unrealized"] for r in _s15_legs),
            "total": sum(r["total"] for r in _s15_legs), "total_n": sum(r.get("total_n", r["total"]) for r in _s15_legs),
            "trades": sum(r["trades"] for r in _s15_legs), "wins": sum(r["wins"] for r in _s15_legs),
            "losses": sum(r["losses"] for r in _s15_legs), "orders": sum(r["orders"] for r in _s15_legs),
        })
    total["total"] = round(total["realized"] + total["unrealized"])
    total["realized"] = round(total["realized"])
    total["unrealized"] = round(total["unrealized"])
    try:
        _attach_daily_stats(ledger["date"], rows, total)      # ⭐ 2026-10-18: 전략별 누적 플러스일/총일수/승률 컬럼(+종합 행)
    except Exception as e:
        logger.warning(f"[일별통계] 계산 실패(무시): {e}")
    return {"date": ledger["date"], "updated": datetime.now(KST).strftime("%H:%M:%S"),
            "dry_run": bool(DRY_RUN), "rows": rows, "total": total,
            "warnings": list(_warnings.values())[:6]}


# ---------------------------------------------------------------
# ⭐ 2026-10-18 신규: 전략별 일별 성과 누적(strategy_daily_stats.json) → 대시보드 수익현황에 컬럼 추가용.
#   days_total = 거래/주문/손익이 있었던 날 수, days_plus = 그중 일 총손익(실현+평가) > 0 인 날 수(양봉일).
#   cum_win_rate = 누적 거래 승률(wins / (wins+losses), 원장 기준 거래 단위). 오늘 값은 원장 최신값으로 매번 덮어쓴다.
#   활동 없는 날(거래·주문·손익 0)은 기록하지 않는다. 대시보드 서버는 row의 days_plus/days_total/cum_win_rate를 표시하면 된다.
# ---------------------------------------------------------------
DAILY_STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "strategy_daily_stats.json")
_daily_stats = {"data": None, "sig": None, "mtime": None}
# ⭐ 2026-10-23 신규: 상승일/하락일 구분용 지수 등락 기록. {"YYYY-MM-DD": 지수 시가 대비 등락률(%)}.
#   strategy_daily_stats.json 의 최상위 "mkt" 키에 같이 저장한다(기존 "days" 구조는 그대로라 종전 파일과 호환).
#   과거 날짜는 intraday_similarity_history_* 파일(meta.prev_close.k200 대비 마지막 k200)에서 자동 복구한다.
_daily_mkt = {}
_daily_mkt_fixed = set()                  # 확정값(백필 --fix-mkt)으로 고정된 날짜: 이력 파일로 재계산하지 않는다
_mkt_tried = set()                       # 이번 실행 중 이력 파일로 한 번 확정해 본 과거 날짜(매 전송마다 파일 재읽기 방지)
_mkt_live = {"ts": 0.0, "d": None}       # 오늘값 갱신 시각(30초 간격)


def _daily_stats_mtime():
    try:
        return os.path.getmtime(DAILY_STATS_FILE)
    except OSError:
        return None


def _load_daily_stats() -> dict:
    # ⭐ 파일이 밖에서 바뀌면(과거분 백필 파일을 복사해 넣는 경우 등) 재시작 없이 다시 읽는다.
    mt = _daily_stats_mtime()
    if _daily_stats["data"] is None or (mt is not None and mt != _daily_stats["mtime"]):
        data = {}
        try:
            if os.path.exists(DAILY_STATS_FILE):
                with open(DAILY_STATS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict) and isinstance(raw.get("days"), dict):
                    data = raw["days"]
                _daily_mkt.clear()
                _daily_mkt_fixed.clear()
                if isinstance(raw, dict) and isinstance(raw.get("mkt_fixed"), list):
                    _daily_mkt_fixed.update(str(x) for x in raw["mkt_fixed"])
                if isinstance(raw, dict) and isinstance(raw.get("mkt"), dict):
                    for _mk, _mv in raw["mkt"].items():
                        try:
                            _f = float(_mv)
                            if math.isfinite(_f):
                                _daily_mkt[str(_mk)] = _f
                        except (TypeError, ValueError):
                            pass
                logger.info(f"[일별통계] {DAILY_STATS_FILE} 읽음 - {len(data)}일")
            else:
                logger.warning(f"[일별통계] 파일 없음: {DAILY_STATS_FILE} (과거분 백필 파일을 이 경로에 두세요)")
        except Exception as e:
            logger.warning(f"[일별통계] 복원 실패(빈 상태로 시작): {e}")
        _daily_stats["data"] = data
        _daily_stats["mtime"] = mt
        _daily_stats["sig"] = None
    return _daily_stats["data"]


_daily_stats_lock = threading.RLock()


def _s15_days_view(days: dict) -> dict:
    """일별 통계(days)에 날짜별 조합4개 합산 기록(S15_SUM_KEY = 4개 레그 합)을 합성한 사본. 합성 기록은 virtual=True 로 표시해 종합 행 합산에서 빠지게 한다."""
    out = {}
    for d, rec_map in days.items():
        legs = [rec_map[k] for k in S15_LEG_KEYS if isinstance(rec_map, dict) and k in rec_map]
        if legs:
            m = dict(rec_map)
            m[S15_SUM_KEY] = {"pnl": sum(x.get("pnl", 0) for x in legs), "trades": sum(x.get("trades", 0) for x in legs),
                              "wins": sum(x.get("wins", 0) for x in legs), "losses": sum(x.get("losses", 0) for x in legs), "virtual": True}
            out[d] = m
        else:
            out[d] = rec_map
    return out


def _attach_daily_stats(date_str: str, rows: list, total: Optional[dict] = None) -> None:
    with _daily_stats_lock:        # 하우스키핑/매매 스레드가 같은 dict 를 동시에 수정·순회하지 않도록
        _attach_daily_stats_impl(date_str, rows, total)


def _attach_daily_stats_impl(date_str: str, rows: list, total: Optional[dict] = None) -> None:
    days = _load_daily_stats()
    today = days.setdefault(date_str, {})
    for r in rows:
        if r["key"] == S15_SUM_KEY:        # ⭐ 2026-12-09: 조합4개 합산 행은 저장하지 않는다(레그 기록이 이미 종합에 들어감). 통계는 아래 view 에서 합성.
            continue
        active = bool(r["trades"] or r["orders"] or r["total"] or r["kospi200_qty"] or r["inverse_qty"])
        if active:
            today[r["key"]] = {"pnl": r.get("total_n", r["total"]), "trades": r["trades"], "wins": r["wins"], "losses": r["losses"],
                               "virtual": bool(r["virtual"])}
        else:
            today.pop(r["key"], None)
    if not today:
        days.pop(date_str, None)
    try:
        _fill_daily_mkt(date_str, days)       # ⭐ 2026-10-23: 날짜별 지수 등락률(상승일/하락일 구분용)
    except Exception as e:
        logger.debug(f"[일별통계] 지수 등락 기록 실패(무시): {e}")
    sig = json.dumps({"d": days, "m": _daily_mkt}, sort_keys=True)
    if sig != _daily_stats["sig"]:
        _daily_stats["sig"] = sig
        try:
            _atomic_write_json(DAILY_STATS_FILE, {"days": days, "mkt": dict(_daily_mkt), "mkt_fixed": sorted(_daily_mkt_fixed)}, ensure_ascii=False)
            _daily_stats["mtime"] = _daily_stats_mtime()
        except Exception as e:
            logger.warning(f"[일별통계] 저장 실패(무시): {e}")
    view = _s15_days_view(days)           # ⭐ 2026-12-09: 조합4개 합산 기록을 합성(virtual=True 라 종합 합산에서는 제외됨)
    for r in rows:
        recs = [d[r["key"]] for d in view.values() if r["key"] in d]
        w = sum(x.get("wins", 0) for x in recs)
        l = sum(x.get("losses", 0) for x in recs)
        r["days_total"] = len(recs)
        r["days_plus"] = sum(1 for x in recs if x.get("pnl", 0) > 0)
        r["cum_trades"] = sum(x.get("trades", 0) for x in recs)
        r["cum_win_rate"] = round(w / (w + l) * 100, 1) if (w + l) > 0 else None
    # ⭐ 종합 행: 실매매(virtual=False) 기록 + 과거 백필(backfill=True) 기록만 합산한다(측정만·가상매매는 종합 제외 - 당일 종합과 동일 규칙).
    #   날짜별 합산 손익 > 0 이면 이익일, 승률은 합산 wins/(wins+losses).
    if isinstance(total, dict):
        d_total = d_plus = tw = tl = tt = 0
        for d in days.values():
            recs = [x for x in d.values() if (not x.get("virtual")) or x.get("backfill")]
            if not recs:
                continue
            d_total += 1
            d_plus += 1 if sum(x.get("pnl", 0) for x in recs) > 0 else 0
            tw += sum(x.get("wins", 0) for x in recs)
            tl += sum(x.get("losses", 0) for x in recs)
            tt += sum(x.get("trades", 0) for x in recs)
        total["days_total"], total["days_plus"], total["cum_trades"] = d_total, d_plus, tt
        total["cum_win_rate"] = round(tw / (tw + tl) * 100, 1) if (tw + tl) > 0 else None
    try:
        _attach_updown_stats(date_str, rows, total, view)     # ⭐ 2026-10-23: 상승일/하락일/전체 구분 합산(대시보드 펼침 메뉴용)
    except Exception as e:
        logger.warning(f"[일별통계] 상승/하락일 집계 실패(무시): {e}")


def _calc_day_market_pct(date_str: str, live: bool = False) -> Optional[float]:
    """그날 지수 등락률(%) — 시가 기준(첫 유효 지수 표본→마지막, _rb_day_pct). 계산 불가 시 KODEX200 전일종가 대비로 대체. 1분 표본 이력의 meta.prev_close.k200 과 마지막 유효 k200 으로 계산한다
    (k200 이 없으면 지수 idx 로 대체). 이력이 없으면 None. live=True 면 메모리 캐시(오늘, 장중엔 잠정값)를 쓴다."""
    doc = None
    try:
        if live:
            doc = _sim_cache_doc(date_str)
        else:
            doc = _read_similarity_journal(_similarity_journal_path(date_str), date_str)
            if doc is None:
                _p = _similarity_history_path(date_str)
                if os.path.exists(_p):
                    with open(_p, "r", encoding="utf-8") as f:
                        _raw = json.load(f)
                    if isinstance(_raw, dict):
                        doc = _raw
    except Exception as e:
        logger.debug(f"[일별통계] {date_str} 표본 이력 읽기 실패(무시): {e}")
        return None
    if not isinstance(doc, dict):
        return None

    def _pos(v):
        try:
            f = float(str(v).replace(",", ""))
            return f if (math.isfinite(f) and f > 0) else None
        except (TypeError, ValueError):
            return None

    pts = list(doc.get("points") or [])
    # ⭐ 시가 기준 통일: 상승일/하락일 = 일중 등락(첫 유효 지수 표본 → 마지막 표본) — 리포트·rb 재현·CB3 와 같은 정의(전일종가 대비 아님).
    try:
        _v_open = _rb_day_pct(_rb_prep(pts)[0])
    except Exception:
        _v_open = None
    if _v_open is not None:
        return _v_open
    prev_map = (doc.get("meta") or {}).get("prev_close") or {}
    for k in ("k200", "idx"):     # 시가 기준 계산 불가 시에만 전일종가 대비로 대체
        prev = _pos(prev_map.get(k))
        if not prev:
            continue
        last = None
        for pt in reversed(pts):
            last = _pos(pt.get(k)) if isinstance(pt, dict) else None
            if last:
                break
        if last:
            return round((last / prev - 1.0) * 100.0, 3)
    return None


def _fill_daily_mkt(date_str: str, days: dict) -> None:
    """오늘값은 30초마다 갱신(장중엔 잠정), 과거 날짜는 이번 실행에서 한 번 이력 파일로 확정한다(파일 없으면 기존 기록 유지)."""
    if _mkt_live["d"] != date_str or time.time() - _mkt_live["ts"] >= 30:
        _mkt_live["d"], _mkt_live["ts"] = date_str, time.time()
        v = _calc_day_market_pct(date_str, live=True)
        if v is not None:
            _daily_mkt[date_str] = v
    for d in list(days.keys()):
        if d == date_str or d in _mkt_tried or d in _daily_mkt_fixed:
            continue
        _mkt_tried.add(d)
        v = _calc_day_market_pct(d)
        if v is not None:
            if abs(v) > 7.0:
                logger.warning(f"[일별통계] {d} 지수 등락 {v}% 비정상 의심 - 이력 meta.prev_close 확인 필요")
            _daily_mkt[d] = v


def _attach_updown_stats(date_str: str, rows: list, total: Optional[dict], days: dict) -> None:
    """전략별(+종합) 누적 손익을 상승일(지수 +) / 하락일(지수 -) / 전체로 나눠 합산해 row["ud"] 에 붙인다.
    pnl=합산손익, days=해당 일수, plus=그중 이익일, wins/losses=청산 승패(승률=wins/(wins+losses)). 상승일=지수 등락>0, 하락일=그 외(보합 포함). 지수 미기록일만 상승/하락 어느 쪽에도 안 넣는다(전체엔 포함)."""
    def acc():
        return {"pnl": 0.0, "days": 0, "plus": 0, "wins": 0, "losses": 0}

    def add(a, recs):
        p = sum(x.get("pnl", 0) for x in recs)
        a["pnl"] += p
        a["days"] += 1
        a["plus"] += 1 if p > 0 else 0
        a["wins"] += sum(x.get("wins", 0) for x in recs)
        a["losses"] += sum(x.get("losses", 0) for x in recs)

    def fin(a):
        w, l = a["wins"], a["losses"]
        return {"pnl": round(a["pnl"]), "days": a["days"], "plus": a["plus"], "wins": w, "losses": l,
                "win_rate": round(w / (w + l) * 100, 1) if (w + l) > 0 else None}

    per = {r["key"]: {"up": acc(), "down": acc(), "all": acc()} for r in rows}
    tot = {"up": acc(), "down": acc(), "all": acc()}
    cnt = {"up": 0, "down": 0, "flat": 0, "unknown": 0}
    unk_dates = []
    for d, rec_map in sorted(days.items()):
        if not isinstance(rec_map, dict) or not rec_map:
            continue
        pct = _daily_mkt.get(d)
        # ⭐ 상세리포트와 같은 기준: 일중 등락 > 0 이면 상승일, 그 외(0 이하, 보합 포함)는 하락일. 지수 값이 없을 때만 미기록.
        b = "unknown" if pct is None else ("up" if pct > 0 else "down")   # 보합(0%)은 하락일에 포함(flat 은 항상 0)
        if b == "unknown":
            unk_dates.append(d)
        for key, rec in rec_map.items():
            if key in per:
                add(per[key]["all"], [rec])
                if b in ("up", "down"):
                    add(per[key][b], [rec])
        recs = [x for x in rec_map.values() if (not x.get("virtual")) or x.get("backfill")]
        if recs:
            cnt[b] += 1          # ⭐ 종합 일수와 같은 기준(실매매+백필 기록이 있는 날)으로 센다: 상승+하락+보합+미기록 = 종합 총일
            add(tot["all"], recs)
            if b in ("up", "down"):
                add(tot[b], recs)
    for r in rows:
        r["ud"] = {b: fin(a) for b, a in per[r["key"]].items()}
    if isinstance(total, dict):
        total["ud"] = {b: fin(a) for b, a in tot.items()}
        total["ud"]["mkt"] = dict(cnt, today_pct=_daily_mkt.get(date_str), unknown_dates=unk_dates[-12:])
    try:
        _rb_attach_rows(rows, total, date_str)       # ⭐ 2026-11-03: 전략별 상승일/하락일/수익/승률을 리포트 기준 값(실거래와 별도 계산)으로 교체
    except Exception as e:
        logger.warning(f"[리포트통계] 대시보드 반영 실패(원장 기준 값 유지): {e}")


# ---------------------------------------------------------------
# ⭐ 2026-11-03 신규: 리포트 기준 전략별 통계(strategy_report_stats.json).
#   대시보드 수익현황의 전략별 상승일/하락일/수익/승률(ud, days_*, cum_*)을 "실거래·가상매매 원장과 무관하게"
#   cons-split v1.12 리포트와 같은 조건으로 따로 계산한다. 실주문·원장·strategy_daily_stats.json 은 건드리지 않는다.
#   - 입력: 일자별 1분 표본 이력(intraday_similarity_history_*.jsonl) → 지난 날짜들만으로 β 추정(리포트와 같은 방식).
#   - 조건(리포트 "백테스트 기준"): 1회 진입 KODEX200 3주 / 인버스는 그 금액에 맞춘 수량(반올림, 최소 1주) / 편도 수수료 0.0037% /
#     신호 후 3초 지연(체결가 = 지연 시각 이하 마지막 표본) / 불리 체결 KODEX200 1.2틱·인버스 0.5틱(마감 청산은 없음) /
#     합의: 하위 전략 "유지 방향" 다수결 + 새 방향 2분 확인 + 합의 소멸 즉시 청산 + 09:50~15:19 매분 평가 / 마감 15:30 전량 청산 /
#     거래정지 의심(09:05 이후 6개 값 3회 연속 동일) 구간은 신규 주문·청산 보류 / 신호 평가 표본 = 슬롯 시각 이하 마지막 표본.
#   - 상승일/하락일: 일중 등락(첫 유효 지수 표본 → 마지막 표본) > 0 이면 상승일, 그 외는 하락일(리포트와 같음. 전일종가 대비 아님).
#   - 승-패/승률: 거래(진입→청산 1건) 손익(수수료 포함) > 0 승, < 0 패, 승률 = 승 / (승 + 패).
#   - 갱신: 장 마감 후(RB_REFRESH_AFTER 이후) 하루 한 번 + 시작 시 빠진 날짜 보충. 장중(08:50~15:40)엔 CPU 경합·β 캐시 충돌을 피하려고 돌리지 않는다.
#   - 수동: python main_trading.py --rb-refresh [--force]   /   python main_trading.py --rb-check (report_basis_reference.json 과 대조)
#   ※ XF 차익역추세(xfpa)는 리포트 설명문대로 새로 구현했다(원본 스크립트 미확인) - --rb-check 로 리포트 수치와 대조해 확인할 것.
# ---------------------------------------------------------------
import bisect as _rb_bisect
import hashlib as _rb_hashlib

RB_STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "strategy_report_stats.json")
RB_REFERENCE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "report_basis_reference.json")
RB_VERSION = "rb-14 (cons-split v1.13.74 + risk5 + CB3안정화 + SW + SW조합3 + 4종1위 + SW4종1위)"
RB_QTY_K200 = 3                                  # 1회 진입 KODEX200 수량(인버스는 같은 금액에 맞춤)
RB_DELAY_SEC = 3                                 # 신호 → 주문 지연
RB_ADVERSE_TICKS = {"kospi200": 1.2, "inverse": 0.5}      # 불리 체결(호가단위 배수). 마감 청산은 적용 안 함
RB_FINAL_CLOSE = "15:30:00"                      # 마감 청산 표기 시각(가격은 일자별 마지막 표본. 실매매 15:25 와 다름 - 리포트 기준)
RB_CONFIRM_MIN = 2                               # 합의 새 방향 확인(분)
RB_REFRESH_AFTER = "15:40:00"                    # 이 시각 이후 오늘 분 계산
RB_BLACKOUT_FROM = "08:50:00"                    # 거래일 이 시각~RB_REFRESH_AFTER 는 계산하지 않는다
RB_REFRESH_RETRY_SEC = 600
RB_RATIO_STALE_TOL = 0.015                      # 리포트 v1.13.15: 지수/KODEX200 비율이 당일 중앙값에서 이 비율 넘게 벗어난 지수 표본은 stale
RB_DATA_START = "2026-09-28"                     # 리포트 자료 시작일. β·XF 임계 등 '지난 날짜'는 이 날짜부터만 쓴다(리포트 xlsx 범위와 같게)
_rb_swap_lock = threading.Lock()
RB_GAP_HOLD_NAMES = ("B8B_GAP_HOLD_SEC", "A10B_GAP_HOLD_SEC", "S4_GAP_HOLD_SEC", "A8_GAP_HOLD_SEC", "A7A_GAP_HOLD_SEC", "V_GAP_HOLD_SEC")
RB_B8B_MIN_VOTES = 0                             # 리포트: B8b 필요 일치 표 수 0(표결 없음) - 실매매 설정(B8B_MIN_VOTES)과 다름
RB_A10B_MIN_VOTES = 3                            # 리포트: A10b 필요 일치 표 수 3 - 실매매 설정(A10B_MIN_VOTES)과 다름
# ⭐ 2026-11-15: 리포트 v1.13.63 본표 = 합의에 위험 관리 5종 적용. 값은 리포트 RISK_DEFAULTS(일 손실 %, 재진입 금지 분, 합산 한도 %, 연속 손실 회, 최소 보유 분).
#   0 으로 바꾸면 해당 규칙을 끈다(전부 0 = 리포트 \"전 레그 위험 관리 없음\" 표). SW 의 C7 레그는 합산 한도를 적용하지 않는다(리포트 동일).
RB_RISK = {"dl": 1.5, "reent": 30, "port": 4.0, "streak": 2, "minhold": 20}
RB_CONSENSUS = {                                 # 리포트 합의 구성(대시보드 키 → 하위 전략, 필요 표 수)
    "c7":   {"subs": ("s6", "a2", "a4", "a7b", "a8", "a8p", "b8b"), "need": 2},
    "c11":  {"subs": ("vh11", "s6", "a2", "a4", "a7b", "a8p", "a8", "b8b", "a10b", "xa11"), "need": 2},   # 리포트 v1.13.26: C10 = 10종, XF 없음(실매매 c11 과 같은 구성)
    "cmax": {"subs": ("a2", "a4", "a7b", "a8", "b8b"), "need": 2},
    "cmin": {"subs": ("a4", "a7b", "xa11", "b8b"), "need": 3},
}
RB_SINGLES = ("s6", "a2", "a4", "a7b", "a8", "a8p", "b8b", "vh11", "a10b", "xa11", "xfpa")      # 하위 전략 단독(유지 방향 = 포지션, S6 는 강도 배수 반영)
RB_CB3_EXTRA = ("a7a", "s4", "s4p")                  # CB3 후보 풀에만 쓰는 하위 전략(파라미터는 리포트 make_subs 와 같음을 확인 - 대시보드 행도 리포트 기준)
RB_CB3_POOL = ("vh11", "s6", "a2", "a4", "a7b", "a7a", "a8", "a8p", "b8b", "a10b", "xa11", "s4", "s4p")   # 리포트 SELECT_BASE
RB_CB3_NEED = 3
RB_XF_PA = {"col": "prog_arb", "sign": -1, "mult": 1.0, "interval": 10, "first": "09:50:00", "last": "15:19:00"}   # 리포트 "XF 차익역추세"
_rb_state = {"data": None, "mtime": None, "running": False, "last_try": 0.0, "done_date": None, "done_sig": None}
_rb_xf_thr_cache: dict = {}


def _rb_sig() -> str:
    """계산 규칙·설정의 지문. 바뀌면 저장된 과거 날짜를 전부 다시 계산한다."""
    subs = sorted({s for sp in RB_CONSENSUS.values() for s in sp["subs"]} | set(RB_SINGLES) | set(RB_CB3_EXTRA) | set(CC1_SUBS) | set(CC2_SUBS) | set(CC3_SUBS) | set(TOP4_SUBS))
    cfg = {"ver": RB_VERSION, "cc1": [list(CC1_SUBS), CC1_NEED, CN_EXTRA_SUBS], "cc2": [list(CC2_SUBS), CC2_NEED], "cc3": [list(CC3_SUBS), CC3_NEED], "top4": [list(TOP4_SUBS), TOP4_NEED], "qty": RB_QTY_K200, "delay": RB_DELAY_SEC, "adv": RB_ADVERSE_TICKS, "close": RB_FINAL_CLOSE,
           "conf": RB_CONFIRM_MIN, "fee": TRADE_FEE_RATE, "cons": {k: [list(v["subs"]), v["need"]] for k, v in RB_CONSENSUS.items()},
           "singles": list(RB_SINGLES), "cb3": [list(RB_CB3_POOL), RB_CB3_NEED, list(RB_CB3_EXTRA), RB_CB3_MINH, RB_CB3_HYST, RB_CB3_FILL], "xf": RB_XF_PA, "start": RB_DATA_START, "rtol": RB_RATIO_STALE_TOL,
           "vv": {s: V_VARIANTS.get(s) for s in subs}, "b8b": [B8B_EDGE, RB_B8B_MIN_VOTES, B8B_INTERVAL_MIN, B8B_FIRST_EVAL, B8B_LAST_EVAL],
           "a10b": [A10B_TOL, RB_A10B_MIN_VOTES, A10B_INTERVAL_MIN, A10B_FIRST_EVAL, A10B_LAST_EVAL], "a8": [A8_INTERVAL_MIN, A8_FIRST_EVAL, A8_LAST_EVAL]}
    return _rb_hashlib.md5(json.dumps(cfg, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def _rb_f(v):
    try:
        f = float(str(v).replace(",", ""))
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _rb_mark_ratio_stale(points: list) -> list:
    """리포트 v1.13.15: 지수/KODEX200 비율이 당일 중앙값에서 RB_RATIO_STALE_TOL 넘게 벗어난 표본(미갱신·갭 직전 값)의 지수를 stale 처리.
    원본 dict 는 건드리지 않고, 표시가 필요한 표본만 복사해 stale_idx=1 을 붙인다. 유효 표본 20개 미만이면 처리하지 않는다(리포트와 같음)."""
    rr = []
    for i, pt in enumerate(points):
        ix, k = _rb_f(pt.get("idx")), _rb_f(pt.get("k200"))
        if ix is not None and k is not None and ix > 0 and k > 0:
            rr.append((i, ix / k))
    if len(rr) < 20:
        return points
    vals = sorted(v for _, v in rr)
    n = len(vals)
    med = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
    if not med > 0:
        return points
    bad = {i for i, v in rr if abs(v / med - 1.0) > RB_RATIO_STALE_TOL and not points[i].get("stale_idx")}
    if not bad:
        return points
    return [dict(pt, stale_idx=1) if i in bad else pt for i, pt in enumerate(points)]


def _rb_prep(points: list) -> tuple:
    """시각순 정렬된 (표본 목록, 초 목록). 표본 시각은 수집 때의 실제 초를 그대로 쓴다(리포트도 '신호 +3초 이하 마지막 표본'을
    실제 시각으로 찾는다 - 분 단위로 내리면 어긋난다). 시가 형성 전(09:01 이전) 표본은 제외한다(리포트 '사용 데이터' 규칙)."""
    rows = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts < _secs("09:01:00"):
            continue
        rows.append((ts, pt))
    rows.sort(key=lambda x: x[0])
    return _rb_mark_ratio_stale([p for _, p in rows]), [t for t, _ in rows]


def _rb_px_at(points: list, tss: list, limit_sec: int, field: str):
    """limit_sec 이하 마지막 양수 값(체결가 = 지연 시각 이하 마지막 표본). 없으면 None."""
    i = _rb_bisect.bisect_right(tss, limit_sec)
    while i > 0:
        i -= 1
        v = _rb_f(points[i].get(field))
        if v is not None and v > 0:
            return v
    return None


def _rb_halt_spans(points: list) -> list:
    """거래정지 의심 구간 [[시작 초, 재개 초 또는 None]] (실매매 _halt_step 과 같은 규칙, 전역 상태는 건드리지 않는다)."""
    spans, streak, halted, prev = [], 0, False, None
    for pt in points:
        t = _secs(pt["t"])
        same = False
        if prev is not None and pt.get("idx") is not None:
            try:
                same = (_halt_sig(pt) == _halt_sig(prev) and HALT_FROM_SEC <= _secs(prev["t"]) and t < HALT_BEFORE_SEC)
            except Exception:
                same = False
        if same:
            streak += 1
            if not halted and streak >= HALT_HOLD_SAMPLES:
                halted = True
                spans.append([t, None])             # 정지 시작 = 연속 동일이 확정된 표본 시각(리포트: 12:42:56 처럼 3번째 반복 표본)
        else:
            if halted:
                halted = False
                if spans and spans[-1][1] is None:
                    spans[-1][1] = t
            streak = 0
        if t >= HALT_BEFORE_SEC and halted:
            halted = False
            if spans and spans[-1][1] is None:
                spans[-1][1] = t
        prev = pt
    return spans


def _rb_in_halt(spans: list, sec: int) -> bool:
    return any(hs <= sec < (he if he is not None else 10 ** 9) for hs, he in spans)


def _rb_day_pct(points: list) -> Optional[float]:
    """일중 등락(%) = 첫 유효 지수 표본 → 마지막 표본(지수 없으면 KODEX200 가격). 리포트의 상승일/하락일 기준."""
    ser = _cx_idx_series(points, 10 ** 6)
    if len(ser) < 2:
        ser = []
        for pt in points:
            v = _rb_f(pt.get("k200"))
            if v is not None and v > 0:
                ser.append((0, v))
    if len(ser) < 2:
        return None
    return round((ser[-1][1] / ser[0][1] - 1.0) * 100.0, 3)


def _rb_xf_changes(points: list, iv: int) -> dict:
    """분 격자(09:00 기준 분 번호) → I분 전 대비 차익 프로그램 순매수 증감."""
    col = RB_XF_PA["col"]
    vals = {}
    pts, tss = _rb_prep(points)
    last = None
    j = 0
    for m in range(0, 391):
        lim = 9 * 3600 + m * 60
        while j < len(pts) and tss[j] <= lim:
            v = _rb_f(pts[j].get(col))
            if v is not None:
                last = v
            j += 1
        vals[m] = last
    out = {}
    for m in range(iv, 391):
        a, b = vals.get(m), vals.get(m - iv)
        if a is not None and b is not None:
            out[m] = a - b
    return out


def _rb_xf_threshold(ds: str, iv: int):
    """지난 날짜 0 아닌 |I분 증감| 중앙값 x 배수. 자료(prog_arb)가 있는 지난 날짜가 없으면 None(신호 없음)."""
    days = _a8_prior_days(ds)
    key = (ds, iv, tuple(days))
    if key in _rb_xf_thr_cache:
        return _rb_xf_thr_cache[key]
    vals = []
    for d in days:
        try:
            ch = _rb_xf_changes(_load_similarity_history(d).get("points") or [], iv)
            vals.extend(abs(x) for x in ch.values() if x != 0)      # 0 변화는 제외한 |변화| 중앙값(리포트와 25/25일 일치)
        except Exception as e:
            logger.debug(f"[리포트통계] {d} XF 임계 계산 제외: {e}")
    thr = None
    if vals:
        vals.sort()
        n = len(vals)
        med = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
        thr = med * float(RB_XF_PA["mult"])
    if len(_rb_xf_thr_cache) > 64:
        _rb_xf_thr_cache.clear()
    _rb_xf_thr_cache[key] = thr
    return thr


def _rb_xf_signal(pts: list, t: int, iv: int, ds: str) -> dict:
    ch = _rb_xf_changes(pts, iv).get(max(int((t - 9 * 3600) // 60), 0))
    thr = _rb_xf_threshold(ds, iv)
    if ch is None or thr is None or abs(ch) <= thr:
        return {"d": None, "flat": False, "mult": 1, "gap": False, "why": "XF 차익: 자료 없음/임계 미달"}
    d = (1 if ch > 0 else -1) * int(RB_XF_PA["sign"])
    return {"d": d, "flat": False, "mult": 1, "gap": False, "why": f"XF 차익 증감 {ch:+,.0f}"}


def _rb_sub_plan(sub: str, shift: int) -> tuple:
    if sub == "xfpa":
        return _secs(RB_XF_PA["first"]) + shift, _secs(RB_XF_PA["last"]), int(RB_XF_PA["interval"])
    return _cn_sub_plan(sub, shift)


def _rb_eval_ts(pts: list, t: int) -> int:
    """리포트식 평가 표본 = 슬롯 시각 이하 마지막 표본(pts 는 이미 슬롯 이하로 잘려 있다). 없으면 슬롯 시각."""
    try:
        return _secs(pts[-1]["t"]) if pts else t
    except Exception:
        return t


def _rb_sub_signal(sub: str, pts: list, t: int, iv: int, cur: int, shift: int, ds: str) -> dict:
    """_cn_sub_signal 과 같은 하위 신호이되, 평가 표본을 슬롯 이하 마지막 표본으로 쓴다."""
    ets = _rb_eval_ts(pts, t)
    if sub == "xfpa":
        return _rb_xf_signal(pts, t, iv, ds)
    if sub == "b8b":
        return _b8b_signal(pts, ets, edge=B8B_EDGE, interval_min=iv, min_votes=RB_B8B_MIN_VOTES, open_shift_sec=shift)
    if sub == "a10b":
        return _a10b_signal(pts, ets, tol=A10B_TOL, interval_min=iv, min_votes=RB_A10B_MIN_VOTES, open_shift_sec=shift)
    if sub == "a8":
        return _a8_signal(pts, t, _a8_get_beta(ds, iv), interval_min=iv)
    if sub == "s4":
        return _s4_signal(pts, ets, interval_min=iv, window_min=S4_WINDOW_MIN, threshold=S4_THRESHOLD, open_shift_sec=shift)
    if sub == "a7a":
        return _a7a_signal(pts, t, _a7a_get_beta(ds, iv), interval_min=iv)
    if sub in CN_EXTRA_SUBS:                           # ⭐ 2026-11-17: 조합 1·2위 전용 하위(a2_45 / a4_10 / a4_60 / a10b_5_2 / s6_60_60_30)
        return _cn_extra_signal(sub, pts, t, iv, shift, ets)
    sp = V_VARIANTS[sub]
    sig = _g_signal(sub, pts, t, ets if sp["kind"] == "s4" else t, iv, {}, ds)
    if not sig.get("gap") and sp.get("xf"):
        sig = _xf_overlay(sp["xf"], sig, pts, t, iv, cur)
    return sig


def _rb_a8_step(st: dict, pts: list, t: int, sig: dict) -> int:
    """_cn_a8_step 과 같은 A8 유지 방향(손절 H10 포함), 진입가 표본만 슬롯 이하 마지막 표본."""
    cur = st["cur"]
    if sig.get("gap"):
        return cur
    d = sig.get("d")
    cpx = _a8_cur_px(pts, t, cur) if cur else None
    act, nb = _a8_h10_step(cur, st.get("entry"), cpx, d, st.get("blk", 0))
    if act == "blocked":
        return cur
    if act == "signal":
        st["blk"] = nb
    if act == "flat":
        st["blk"], st["entry"] = nb, None
        return 0
    if d is None or d == cur:
        return cur
    px = _rb_px_at(pts, [_secs(p["t"]) for p in pts], _rb_eval_ts(pts, t), "k200" if d > 0 else "inv")
    st["entry"] = float(px) if px else _a8_cur_px(pts, t, d)
    return 1 if d > 0 else -1


def _rb_sub_hist(sub: str, points: list, tss: list, shift: int, ds: str, halts: list = None) -> list:
    """하위 전략의 하루 유지 방향 이력 [(평가 초, 방향, 강도 배수)]. 시각 t 의 신호는 t 이하 표본만으로 계산한다."""
    first, last, iv = _rb_sub_plan(sub, shift)
    st = {"cur": 0, "entry": None, "blk": 0}
    hist, t, step = [], first, max(iv, 1) * 60
    kind, last_mult = V_VARIANTS.get(sub, {}).get("kind"), 1.0
    while t <= last:
        if halts and _rb_in_halt(halts, t):          # 거래정지 의심 구간의 평가 슬롯은 건너뛴다(리포트: 신호 갱신·주문 보류)
            t += step
            continue
        pts = points[:_rb_bisect.bisect_right(tss, t)]
        try:
            sig = _rb_sub_signal(sub, pts, t, iv, st["cur"], shift, ds)
        except Exception as e:
            logger.debug(f"[리포트통계] {ds} {sub} {_b8b_hms(t)} 신호 계산 실패(무시): {e}")
            sig = {"gap": True}
        new = st["cur"]
        if sub == "a8":
            new = _rb_a8_step(st, pts, t, sig)
        elif sig.get("gap"):
            pass
        elif sig.get("flat"):
            new = 0
        elif sig.get("d") is not None:
            new = 1 if sig["d"] > 0 else -1
        mult = float(sig.get("mult") or 1) if new else 1.0
        resize = kind == "pce" and new and not sig.get("gap") and sig.get("d") is not None and mult != last_mult
        if new != st["cur"] or resize or (kind == "pcf" and new):
            hist.append((t, new, mult))
            st["cur"], last_mult = new, mult
        t += step
    return hist


def _rb_dir_at(hist: list, t: int) -> int:
    d = 0
    for ts, dd, _m in hist:
        if ts <= t:
            d = dd
        else:
            break
    return d


def _rb_mult_at(hist: list, t: int) -> float:
    m = 1.0
    for ts, dd, mm in hist:
        if ts <= t:
            m = mm if dd else 1.0
        else:
            break
    return m


def _rb_open(points: list, tss: list, slot: int, d: int, mult: float):
    """진입: 신호 + 지연 시각 이하 마지막 표본에서 불리 체결. 인버스 수량 = round(3 x 그 시점 KODEX200가 / 인버스 체결가), 최소 1주."""
    tf = slot + RB_DELAY_SEC
    k = _rb_px_at(points, tss, tf, "k200")
    iv = _rb_px_at(points, tss, tf, "inv")
    if not k or not iv:
        return None
    if d > 0:
        px = k + RB_ADVERSE_TICKS["kospi200"] * _xf_etf_tick(k)
        qty = max(1, int(RB_QTY_K200 * mult + 0.5))
    else:
        px = iv + RB_ADVERSE_TICKS["inverse"] * _xf_etf_tick(iv)
        qty = max(1, int(round(RB_QTY_K200 * mult * k / px)))      # 리포트 entry_qty 와 같은 파이썬 round(짝수 반올림)
    return {"dir": d, "qty": qty, "px": px, "t": slot, "cost": qty * px * (1 + TRADE_FEE_RATE)}


def _rb_close(points: list, tss: list, pos: dict, slot: int, final: bool = False):
    """청산: 매도는 불리 방향(낮게). 마감 청산은 불리 체결 없음. 가격을 모르면 None(포지션 유지)."""
    tf = 10 ** 9 if final else slot + RB_DELAY_SEC      # 마감 청산 = 일자별 마지막 점(리포트)
    fld, tk = ("k200", "kospi200") if pos["dir"] > 0 else ("inv", "inverse")
    base = _rb_px_at(points, tss, tf, fld)
    if not base:
        return None
    px = base if final else base - RB_ADVERSE_TICKS[tk] * _xf_etf_tick(base)
    pnl = pos["qty"] * px * (1 - TRADE_FEE_RATE) - pos["cost"]
    t_out = (int(tss[-1]) if tss else slot) if final else slot      # 리포트: 마감 청산 시각 = 그날 마지막 표본(노출 비중 계산용)
    return {"dir": pos["dir"], "t_in": pos["t"], "t_out": t_out, "qty": pos["qty"], "pnl": pnl, "cost": pos["cost"]}


def _rb_run(points: list, tss: list, slots: list, halts: list, hists: list, need: int, conf: int, use_mult: bool = False, dn_idx=None, above=None) -> list:
    """합의(hists 여러 개, need 표, conf 분 확인) 또는 단독(hists 1개, need 1, conf 1)의 하루 거래 목록."""
    trades, pos = [], None

    def target(t: int) -> int:
        ds_ = [_rb_dir_at(h, t) for h in hists]
        up, dn = sum(1 for x in ds_ if x > 0), sum(1 for x in ds_ if x < 0)
        if up >= need and up > dn:
            return 1
        if dn >= need and dn > up:
            return -1
        return 0

    if dn_idx:                                           # CB3 롱 요구: 하락 전용 중 1종 이상이 롱일 때만 롱 목표(시가 위 분은 면제)
        _plain = target

        def target(t: int) -> int:
            g = _plain(t)
            if g > 0 and not any(_rb_dir_at(hists[j], t) > 0 for j in dn_idx) and not (above and above(t)):
                return 0
            return g

    for slot in slots:
        if _rb_in_halt(halts, slot):
            continue
        tgt = target(slot)
        if len(hists) >= 3 and _cons_vetoed(target, points, slot, tgt):
            tgt = 0
        if tgt == 0:
            if pos:
                tr = _rb_close(points, tss, pos, slot)
                if tr:
                    trades.append(tr)
                    pos = None
            continue
        if any(target(slot - 60 * k) != tgt for k in range(1, conf)):
            continue
        if pos and pos["dir"] == tgt:
            continue
        if pos:
            tr = _rb_close(points, tss, pos, slot)
            if not tr:
                continue
            trades.append(tr)
            pos = None
        if not _flow_same(points, slot):
            pos = _rb_open(points, tss, slot, tgt, _rb_mult_at(hists[0], slot) if use_mult else 1.0)
    if pos:
        tr = _rb_close(points, tss, pos, _secs(RB_FINAL_CLOSE), final=True)
        if tr:
            trades.append(tr)
    return trades


def _rb_run_changes(points: list, tss: list, halts: list, hist: list, spec: Optional[dict] = None) -> list:
    """spec 이 있으면 실매매 규칙 반영: pce 순노출 비중(부분 청산·추가), pcf 최소 보유, pcf/pce 당일 실현손실 한도(신규·추가 차단), ramp 분할진입."""
    spec = spec or {}
    kind = spec.get("kind")
    sized = kind in ("pce", "ramp")
    hold = int(spec.get("min_hold_min") or 0) * 60 if kind == "pcf" else 0
    pct = float(spec.get("loss_limit_pct") or 0) if kind in ("pcf", "pce") and spec.get("loss_on") else 0.0
    trades, pos = [], None

    def blocked(t):
        if not pct:
            return False
        k = _rb_px_at(points, tss, t, "k200")
        done = sum(x["pnl"] for x in trades)
        return bool(k) and done <= -RB_QTY_K200 * k * pct / 100.0

    for t, d, m in hist:
        if _rb_in_halt(halts, t):
            continue
        if d and pos and pos["dir"] == d and not sized:
            continue
        if d and pos and pos["dir"] != d and hold and t - pos["t"] < hold:
            continue
        if pos and d != pos["dir"]:
            tr = _rb_close(points, tss, pos, t)
            if not tr:
                continue
            trades.append(tr)
            pos = None
        if not d:
            continue
        full = _rb_open(points, tss, t, d, 1.0)
        if not full:
            continue
        want = int(full["qty"] * m + 0.5 + 1e-9) if sized else full["qty"]
        unit = full["cost"] / full["qty"]
        if not pos:
            if want > 0 and not blocked(t) and not _flow_same(points, t):
                pos = dict(full, qty=want, cost=want * unit)
            continue
        diff = want - pos["qty"]
        if abs(diff) < max(1, int(math.ceil(full["qty"] * float(spec.get("rebal_min_frac") or 0.0) - 1e-9))):
            continue
        if diff > 0:
            if not blocked(t):
                pos = dict(pos, qty=want, cost=pos["cost"] + diff * unit)
        else:
            part = -diff / pos["qty"]
            tr = _rb_close(points, tss, dict(pos, qty=-diff, cost=pos["cost"] * part), t)
            if tr:
                trades.append(tr)
                pos = dict(pos, qty=want, cost=pos["cost"] * (1 - part)) if want else None
    if pos:
        tr = _rb_close(points, tss, pos, _secs(RB_FINAL_CLOSE), final=True)
        if tr:
            trades.append(tr)
    return trades


def _rb_hold_frac(trades: list, direction: int) -> float:
    """노출보정초과용 보유 비중: 09:50~15:30 중 그 방향 보유 시간 비율의 합(리포트 exposure_excess)."""
    a0, b0 = _secs("09:50:00"), _secs("15:30:00")
    tot = 0.0
    for t in trades:
        if (t["dir"] > 0) != (direction > 0):
            continue
        a, b = max(t["t_in"], a0), min(t["t_out"], b0)
        tot += max(b - a, 0) / (b0 - a0)
    return tot


def _rb_rec(trades: list) -> dict:
    pnl = sum(t["pnl"] for t in trades)
    return {"pnl": round(pnl, 2), "trades": len(trades), "fl": round(_rb_hold_frac(trades, 1), 6), "fi": round(_rb_hold_frac(trades, -1), 6),
            "wins": sum(1 for t in trades if t["pnl"] > 0), "losses": sum(1 for t in trades if t["pnl"] < 0),
            "wq": sum(t["qty"] for t in trades if t["pnl"] > 0), "tq": sum(t["qty"] for t in trades),      # 승률 계산용(수량)
            "long": round(sum(t["pnl"] for t in trades if t["dir"] > 0), 2), "inv": round(sum(t["pnl"] for t in trades if t["dir"] < 0), 2),
            "tr": [["L" if t["dir"] > 0 else "I", _b8b_hms(t["t_in"])[:5], _b8b_hms(t["t_out"])[:5], t["qty"], round(t["pnl"])] for t in trades]}


RB_CB3_MINH = 8     # 2026-11-19: 3→8 (리포트 cons-split v1.13.74 와 동일)
RB_CB3_HYST = 2     # 교체 히스테리시스: 직전 선정 종목은 순위 k+2 안이면 유지
RB_CB3_FILL = False  # 필터 통과 2종 미만일 때 순위로 채우는 fallback 제거


def _rb_cb3_pick(keys, U, D, okset, prev=None, k_each=2, hyst=None, fill=None):
    """리포트 cb3_pick 과 같은 규칙(백테스트·실매매 공용)."""
    hyst = RB_CB3_HYST if hyst is None else hyst
    fill = RB_CB3_FILL if fill is None else fill
    pu, pd_, pb = (list(prev[0]), list(prev[1]), list(prev[2])) if prev else ([], [], [])

    def take(ranked, incumb):
        keep = [k for k in incumb if k in ranked[:k_each + hyst]][:k_each]
        return keep + [k for k in ranked if k not in keep][:k_each - len(keep)]
    byrank = sorted(keys, key=lambda k: -min(U[k], D[k]))
    if okset is None:
        both = take(byrank, pb)
    else:
        ok = [k for k in byrank if k in okset]
        both = take(ok, pb)
        if fill and len(both) < k_each:
            both += [k for k in byrank if k not in both][:k_each - len(both)]
    rest = [k for k in keys if k not in both]
    upo = take(sorted(rest, key=lambda k: -(U[k] - max(D[k], 0))), pu)
    rest2 = [k for k in rest if k not in upo]
    dno = take(sorted(rest2, key=lambda k: -(D[k] - max(U[k], 0))), pd_)
    return upo, dno, both


def _rb_cb3_prev(ds: Optional[str], cb3sel: Optional[dict]):
    """ds 이전 가장 최근 날짜의 선정(히스테리시스 기준). ds=None 이면 마지막 날짜의 선정."""
    if not cb3sel:
        return None
    ks = sorted(d for d in cb3sel if (ds is None or d < ds))
    if not ks:
        return None
    o = cb3sel[ks[-1]] or {}
    return (list(o.get("up") or []), list(o.get("dn") or []), list(o.get("both") or []))


def _rb_cb3_select(ds: Optional[str], days: dict, mkt: dict, minh: Optional[int] = None, k_each: int = 2, prev=None):
    """CB3 선정(리포트 cb3_select v1.13.74): ds 이전 날짜의 하위 전략 손익으로 (상승 전용, 하락 전용, 양쪽) 고르기. 상승/하락 각 minh일 미만이면 None."""
    minh = RB_CB3_MINH if minh is None else minh
    past = sorted(d for d in days if (ds is None or d < ds) and mkt.get(d) is not None)
    up = [d for d in past if mkt[d] > 0]
    dn = [d for d in past if mkt[d] <= 0]
    if len(up) < minh or len(dn) < minh:
        return None
    keys = list(RB_CB3_POOL)
    pnl = lambda k, d: float(((days[d] or {}).get(k) or {}).get("pnl", 0) or 0)
    exv = lambda k, d: float(((days[d] or {}).get(k) or {}).get("ex", 0) or 0)
    U = {k: sum(pnl(k, d) for d in up) for k in keys}
    D = {k: sum(pnl(k, d) for d in dn) for k in keys}
    half = lambda L: (L[:(len(L) + 1) // 2], L[(len(L) + 1) // 2:])
    uf, ub = half(up)
    df_, db = half(dn)
    seg = lambda k, L: sum(pnl(k, d) for d in L)
    okset = {k for k in keys if all(seg(k, L) > 0 for L in (uf, ub, df_, db))
             and sum(exv(k, d) for d in up) > 0 and sum(exv(k, d) for d in dn) > 0}
    return _rb_cb3_pick(keys, U, D, okset, prev, k_each)


def _rb_above_open_fn(points: list):
    """분 시각 t 의 마지막 유효 지수가 시가(첫 유효 지수)보다 높은지 판단하는 함수(CB3 롱 요구 면제)."""
    ser = _cx_idx_series(points, 10 ** 6)
    if len(ser) < 2:
        return lambda t: False
    tl, vl, ref = [x[0] for x in ser], [x[1] for x in ser], ser[0][1]

    def f(t: int) -> bool:
        i = _rb_bisect.bisect_right(tl, t) - 1
        return i >= 0 and vl[i] > ref
    return f


# ⭐ 2026-11-15 신규: SW 10시 스위치 계열(기본 + 변형 + 사전C7)을 리포트 cons-split v1.13.63 규칙으로 재현한다(대시보드 "리포트 참조" 값).
#   - 판정/레그 구성은 리포트 sw_dynamic 과 같다. 레그 손익은 리포트 가중(레그 2개면 각 1/2, 1개면 1배)이라 두 레그의 합이 리포트의 SW 한 줄과 같다.
#   - C7 레그는 리포트 본표와 같이 위험 관리(일 손실 한도·재진입 금지·연속 손실·최소 보유; 합산 한도 제외)를 적용하고, 기본형은 10:00 슬롯부터 합의를 새로 돌린다.
#     A7b/A8p 레그는 10:00 유지 방향을 넘겨받아 변경만 따른다(위험 관리 없음). hand 변형은 09:50 풀 비중 → 10:00 에 줄이는 몫을 불리 체결로 정리, 사전C7 은 10:00 전량 청산.
#   - 실매매도 같은 기준이다: SW 의 C7 레그는 위험관리 설정을 따르고(합산 한도 제외), A7b/A8p 단독 레그는 미적용(SW_RISK_EXEMPT_KEYS).
def _rb_cons_timeline(hists: list, need: int, conf: int, slots: list) -> list:
    """합의(need 표, conf 분 확인, 합의 소멸 즉시 청산)의 방향 변경 이력 [(시각, 방향, 1.0)]. _rb_run 과 같은 판정."""
    def tg(t: int) -> int:
        ds_ = [_rb_dir_at(h, t) for h in hists]
        up, dn = sum(1 for x in ds_ if x > 0), sum(1 for x in ds_ if x < 0)
        if up >= need and up > dn:
            return 1
        if dn >= need and dn > up:
            return -1
        return 0
    out, cur = [], 0
    for slot in slots:
        g = tg(slot)
        if g == 0:
            nd = 0
        elif all(tg(slot - 60 * k) == g for k in range(1, conf)):
            nd = g
        else:
            continue
        if nd != cur:
            out.append((slot, nd, 1.0))
            cur = nd
    return out


def _rb_from_t0(hist: list, t0: int) -> list:
    """t0 시각의 유지 방향을 t0 에 넘겨받고 이후 변경만 따르는 이력."""
    d0 = _rb_dir_at(hist, t0)
    return [(t0, d0, 1.0)] + [(ts, d, m) for ts, d, m in hist if ts > t0]


def _rb_ramp(cmds: list, spec: dict, shift: int) -> list:
    """합의 명령에 분할진입(spec["ramp"]) 비중을 입힌다."""
    steps = sorted((_secs(t) + shift, float(f)) for t, f in spec["ramp"])
    by = {t: d for t, d, _ in cmds}
    out, cur = [], 0
    for t in sorted(set(by) | {s for s, _ in steps}):
        cur = by.get(t, cur)
        frac = max([f for s, f in steps if t >= s] or [0.0]) if t <= steps[-1][0] else 1.0
        out.append((t, cur if frac else 0, frac))
    return out


def _rb_scale(trades: list, w: float) -> list:
    return [dict(t, pnl=t["pnl"] * w, qty=round(t["qty"] * w, 2)) for t in trades if w > 0]


def _rb_split_trades(points: list, tss: list, trades: list, t0: int, w_after: float) -> list:
    """09:50 부터 풀 비중으로 운용한 거래 목록을 t0 에서 w_after 비중으로 줄인다(리포트 _sw_scaled/_sw_pre).
    t0 이전에 끝난 거래=풀 비중 / t0 이후 진입=비중 w_after / t0 에 걸친 거래=줄이는 몫(1-w_after)을 t0 불리 체결로 정리하고 나머지는 끝까지 유지."""
    out = []
    for tr in trades:
        if tr["t_out"] <= t0:
            out.append(tr)
        elif tr["t_in"] >= t0:
            out += _rb_scale([tr], w_after)
        else:
            if w_after < 1.0:
                pos = {"dir": tr["dir"], "qty": tr["qty"], "cost": tr["cost"], "t": tr["t_in"]}
                cut = _rb_close(points, tss, pos, t0)
                if cut:
                    out += _rb_scale([dict(cut, t_out=t0)], 1.0 - w_after)
                else:
                    out.append(tr)                      # t0 가격을 몰라 정리 못 하면 줄이지 않고 그대로(보수적)
                    continue
            out += _rb_scale([tr], w_after)
    return out


def _rb_ref_notional(points: list, tss: list, shift: int) -> float:
    """리포트 ref_notional: KODEX200 3주 금액(당일 09:50 가격). 일 손실·합산 한도의 기준 금액."""
    k = _rb_px_at(points, tss, _secs("09:50:00") + shift, "k200")
    return float(RB_QTY_K200 * k) if k else 0.0


def _rb_cons_risk(points: list, tss: list, slots: list, halts: list, hists: list, need: int, conf: int, ref: float,
                  risk: Optional[dict] = None, first: Optional[int] = None) -> tuple:
    """리포트 _cons_risk 이식: 합의 + 위험 관리(일 손실 한도·손실 청산 후 같은 방향 재진입 금지·연속 손실·최소 보유).
    반환 (명령[(시각, 목표방향, 1.0)], 슬롯별 평가손익, 슬롯별 보유방향). 합산 한도는 _rb_port_limit 에서."""
    rk = RB_RISK if risk is None else risk
    dl, reent, streak, minhold = rk.get("dl") or 0, rk.get("reent") or 0, rk.get("streak") or 0, rk.get("minhold") or 0
    thr = dl / 100.0 * ref if (dl > 0 and ref > 0) else None

    def target(t: int) -> int:
        ds_ = [_rb_dir_at(h, t) for h in hists]
        up, dn = sum(1 for x in ds_ if x > 0), sum(1 for x in ds_ if x < 0)
        return 1 if (up >= need and up > dn) else (-1 if (dn >= need and dn > up) else 0)

    cmds, pos, realized, done, last_tot = [], None, 0.0, False, 0.0
    ban_dir, ban_until, loss_run, ent_t = 0, -1, 0, None
    tot_b, cur_b = {}, {}

    def cpnl(t: int) -> float:
        tr = _rb_close(points, tss, pos, t)
        return tr["pnl"] if tr else 0.0

    for t in slots:
        if first is not None and t < first:
            continue
        cur = pos["dir"] if pos else 0
        if done:
            tot_b[t], cur_b[t] = last_tot, 0
            continue
        if _rb_in_halt(halts, t):
            tot_b[t], cur_b[t] = last_tot, cur
            continue
        tot = realized + (cpnl(t) if pos else 0.0)
        tot_b[t], cur_b[t], last_tot = tot, cur, tot
        if thr is not None and tot <= -thr:                      # 합의별 일 손실 한도: 청산하고 당일 종료
            if pos:
                cmds.append((t, 0, 1.0))
                realized += cpnl(t)
                pos = None
            done, last_tot = True, realized
            continue
        tg = target(t)
        if len(hists) >= 3 and _cons_vetoed(target, points, t, tg):
            tg = 0
        if tg == 0:
            if pos and minhold and (t - ent_t) < int(minhold) * 60:
                continue                                         # 최소 보유 시간 안: 합의 소멸 청산 보류
            if pos:
                pnl = cpnl(t)
                realized += pnl
                cmds.append((t, 0, 1.0))
                if reent and pnl < 0:
                    ban_dir, ban_until = pos["dir"], t + int(reent) * 60
                loss_run = loss_run + 1 if pnl < 0 else 0
                pos = None
                if streak and loss_run >= streak:
                    done, last_tot = True, realized
            continue
        if any(target(t - 60 * k) != tg for k in range(1, conf)):
            continue                                             # 확인 대기(보유 유지)
        if tg != (pos["dir"] if pos else 0):
            if reent and tg == ban_dir and t < ban_until:
                continue                                         # 재진입 금지 구간
            if _flow_same(points, t):                            # 필터1: 신규 진입만 건너뛴다(반대 보유분은 청산)
                if pos:
                    pnl = cpnl(t)
                    realized += pnl
                    cmds.append((t, 0, 1.0))
                    pos = None
                continue
            npos = _rb_open(points, tss, t, tg, 1.0)
            if npos is None:
                continue
            if pos:                                              # 방향 전환: 이전 포지션 정산
                pnl = cpnl(t)
                realized += pnl
                if reent and pnl < 0:
                    ban_dir, ban_until = pos["dir"], t + int(reent) * 60
                loss_run = loss_run + 1 if pnl < 0 else 0
                if streak and loss_run >= streak:                # 연속 손실: 새 방향은 열지 않고 청산만 하고 당일 종료
                    cmds.append((t, 0, 1.0))
                    pos, done, last_tot = None, True, realized
                    continue
            cmds.append((t, tg, 1.0))
            ent_t, pos = t, npos
    return cmds, tot_b, cur_b


def _rb_port_limit(slots: list, items: dict, pct: float, ref: float) -> dict:
    """리포트 portfolio_limit: 합의들의 (실현+평가) 손익 합이 -pct% x 기준금액 이하가 되는 첫 분에 모두 청산하고 당일 종료."""
    if not pct or pct <= 0 or not items or ref <= 0:
        return {k: it[0] for k, it in items.items()}
    mk = None
    for t in slots:
        if sum(it[1].get(t, 0.0) for it in items.values()) <= -pct / 100.0 * ref:
            mk = t
            break
    if mk is None:
        return {k: it[0] for k, it in items.items()}
    out = {}
    for k, (cmds, _tb, cb) in items.items():
        kept = [c for c in cmds if c[0] < mk]
        if cb.get(mk, 0) != 0 or (kept and kept[-1][1] != 0):
            kept.append((mk, 0, 1.0))
        out[k] = kept
    return out


def _rb_sw_legs(name, zone: str, f10: float, o10: float, c7d: int, a7d: int) -> tuple:
    """실매매 _swv_plan 과 같은 레그 구성. name=None 이면 기본 SW."""
    is_up, is_dn = zone == "up", zone == "dn"
    up_legs, dn_legs = ("c7", "a7b"), ("c7", "a8p")
    legs = up_legs if is_up else (dn_legs if is_dn else ("c7",))
    ok_k = (o10 == o10) and o10 > 0
    ok_kf = ok_k and (f10 == f10) and f10 > 0
    if name == "tri":
        if is_up and a7d < 0:
            legs = ("c7",)
    elif name in ("fl", "flh"):
        legs = (up_legs if (f10 + o10) > 0 else dn_legs) if (f10 == f10 and o10 == o10) else ("c7",)
    elif name in ("ki", "kf"):
        if is_up and not (ok_k if name == "ki" else ok_kf):
            legs = ("c7",)
    elif name in ("kix", "kfx"):
        okx = ok_k if name == "kix" else ok_kf
        legs = (("a7b",) if okx else ()) if is_up else (("a8p",) if is_dn else ())
    elif name in ("cl", "clu", "ck1", "ck2", "ck1u", "ck2u"):
        okx = True if name in ("cl", "clu") else (ok_k if name in ("ck1", "ck1u") else ok_kf)
        if is_up and c7d > 0 and okx:
            legs = up_legs
        elif is_dn and name not in ("clu", "ck1u", "ck2u"):
            legs = dn_legs
        else:
            legs = ("c7",)
    return tuple(legs)


def _rb_sw_recs(points: list, tss: list, slots: list, halts: list, hists: dict, ds: str, shift: int) -> dict:
    """SW 계열 전략 키별 일 기록(리포트 sw_dynamic 이식). 실패하면 빈 dict(다른 전략 재현에는 영향 없음).
    C7 레그는 위험 관리 5종(합산 한도 제외) 적용, A7b/A8p 레그는 미적용(리포트 기본)."""
    recs = {}
    try:
        t0 = _secs(SW_JUDGE_TIME) + shift
        zone, _gap, _tj = _sw_zone(points, ds)
        f10, o10 = _swv_flow_at(points, t0)
        c7subs = RB_CONSENSUS["c7"]["subs"]
        need7 = int(RB_CONSENSUS["c7"]["need"])
        hs7 = [hists[x] for x in c7subs]
        ref = _rb_ref_notional(points, tss, shift)
        sl0 = [x for x in slots if x >= t0]
        # 09:50 부터 풀 비중(early) / 10:00 부터 새로 시작(fresh) 의 C7 거래 - 둘 다 위험 관리 적용
        cm_e, _a, _b = _rb_cons_risk(points, tss, slots, halts, hs7, need7, RB_CONFIRM_MIN, ref)
        trE = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm_e])
        cm_f, _a, _b = _rb_cons_risk(points, tss, sl0, halts, hs7, need7, RB_CONFIRM_MIN, ref, first=t0)
        trF = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm_f])
        c7d = 0
        for tr in trE:
            if tr["t_in"] <= t0 < tr["t_out"]:
                c7d = 1 if tr["dir"] > 0 else -1
        a7d = _rb_dir_at(hists["a7b"], t0)
        plans = [(None, "swc", "swx", False)] + [(n, f"sw{n}c", f"sw{n}x", bool(h)) for n, _l, h, _d in SWV_DEFS]
        for name, kc, kx, hand in plans:
            legs = _rb_sw_legs(name, zone, f10, o10, c7d, a7d)
            w = 1.0 / len(legs) if legs else 0.0
            if name in SWPC_GATE_NAMES:         # ⭐ 2026-11-22: PC게이트 충돌일 비중 배수(실매매 _swv_prepare 와 같게)
                _gs = _swpc_gate(points, ds, zone)["scale"]
                if _gs is not None:
                    w *= _gs
            if "c7" in legs and (name not in SWV_X_ONLY):
                trc = _rb_split_trades(points, tss, trE, t0, w) if hand else _rb_scale(trF, w)
            else:
                trc = []
            if name not in SWV_X_ONLY:
                recs[kc] = _rb_rec(trc)
            xs = "a7b" if "a7b" in legs else ("a8p" if "a8p" in legs else None)
            trx = _rb_scale(_rb_run_changes(points, tss, halts, _rb_from_t0(hists[xs], t0)), w) if xs else []
            recs[kx] = _rb_rec(trx)
        recs[SWV_PRE_KEY] = _rb_rec(_rb_split_trades(points, tss, trE, t0, 0.0))      # 사전C7: 09:50~10:00 풀 비중, 10:00 전량 청산
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} SW 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-17: SW 조합1위 교체(sw1c/sw1x) - 기본 SW 와 같은 판정·레그 구성에서 C7 레그 자리만 조합 1위(10:00 부터 새로 시작, 위험 관리 적용·합산 한도 제외)
        t0 = _secs(SW_JUDGE_TIME) + shift
        zone, _gap, _tj = _sw_zone(points, ds)
        legs1 = _rb_sw_legs(None, zone, float("nan"), float("nan"), 0, 0)
        w1 = 1.0 / len(legs1) if legs1 else 0.0
        ref = _rb_ref_notional(points, tss, shift)
        sl0 = [x for x in slots if x >= t0]
        cm1, _a, _b = _rb_cons_risk(points, tss, sl0, halts, [hists[x] for x in CC1_SUBS], CC1_NEED, RB_CONFIRM_MIN, ref, first=t0)
        tr1 = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm1])
        recs["sw1c"] = _rb_rec(_rb_scale(tr1, w1) if "c7" in legs1 else [])
        xs1 = "a7b" if "a7b" in legs1 else ("a8p" if "a8p" in legs1 else None)
        recs["sw1x"] = _rb_rec(_rb_scale(_rb_run_changes(points, tss, halts, _rb_from_t0(hists[xs1], t0)), w1) if xs1 else [])
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} SW 5종1위 교체 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-17: SW 5종2위 교체(sw2c/sw2x) - 조합1위 교체와 같은 구성, C7 레그 자리만 조합 2위(3표/7종)
        t0 = _secs(SW_JUDGE_TIME) + shift
        zone, _gap, _tj = _sw_zone(points, ds)
        legs2 = _rb_sw_legs(None, zone, float("nan"), float("nan"), 0, 0)
        w2 = 1.0 / len(legs2) if legs2 else 0.0
        ref = _rb_ref_notional(points, tss, shift)
        sl0 = [x for x in slots if x >= t0]
        cm2, _a, _b = _rb_cons_risk(points, tss, sl0, halts, [hists[x] for x in CC2_SUBS], CC2_NEED, RB_CONFIRM_MIN, ref, first=t0)
        tr2 = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm2])
        recs["sw2c"] = _rb_rec(_rb_scale(tr2, w2) if "c7" in legs2 else [])
        xs2 = "a7b" if "a7b" in legs2 else ("a8p" if "a8p" in legs2 else None)
        recs["sw2x"] = _rb_rec(_rb_scale(_rb_run_changes(points, tss, halts, _rb_from_t0(hists[xs2], t0)), w2) if xs2 else [])
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} SW 5종2위 교체 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-18: SW 조합3 교체(sw3c/sw3x) - 조합1위 교체와 같은 구성, C7 레그 자리만 조합 3(v73 1위, 2표/3종)
        t0 = _secs(SW_JUDGE_TIME) + shift
        zone, _gap, _tj = _sw_zone(points, ds)
        legs3 = _rb_sw_legs(None, zone, float("nan"), float("nan"), 0, 0)
        w3 = 1.0 / len(legs3) if legs3 else 0.0
        ref = _rb_ref_notional(points, tss, shift)
        sl0 = [x for x in slots if x >= t0]
        cm3, _a, _b = _rb_cons_risk(points, tss, sl0, halts, [hists[x] for x in CC3_SUBS], CC3_NEED, RB_CONFIRM_MIN, ref, first=t0)
        tr3 = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm3])
        recs["sw3c"] = _rb_rec(_rb_scale(tr3, w3) if "c7" in legs3 else [])
        xs3 = "a7b" if "a7b" in legs3 else ("a8p" if "a8p" in legs3 else None)
        recs["sw3x"] = _rb_rec(_rb_scale(_rb_run_changes(points, tss, halts, _rb_from_t0(hists[xs3], t0)), w3) if xs3 else [])
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} SW 3종1위 교체 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-23: SW 4종1위 교체(sw4c/sw4x) - 5종1위 교체와 같은 구성, C7 레그 자리만 4종1위(2표/4종)
        t0 = _secs(SW_JUDGE_TIME) + shift
        zone, _gap, _tj = _sw_zone(points, ds)
        legs4 = _rb_sw_legs(None, zone, float("nan"), float("nan"), 0, 0)
        w4 = 1.0 / len(legs4) if legs4 else 0.0
        ref = _rb_ref_notional(points, tss, shift)
        sl0 = [x for x in slots if x >= t0]
        cm4, _a, _b = _rb_cons_risk(points, tss, sl0, halts, [hists[x] for x in TOP4_SUBS], TOP4_NEED, RB_CONFIRM_MIN, ref, first=t0)
        tr4 = _rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm4])
        recs["sw4c"] = _rb_rec(_rb_scale(tr4, w4) if "c7" in legs4 else [])
        xs4_ = "a7b" if "a7b" in legs4 else ("a8p" if "a8p" in legs4 else None)
        recs["sw4x"] = _rb_rec(_rb_scale(_rb_run_changes(points, tss, halts, _rb_from_t0(hists[xs4_], t0)), w4) if xs4_ else [])
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} SW 4종1위 교체 재현 실패(무시): {e}")
    return recs


def _rb_replay_day_impl(ds: str, prior: Optional[tuple] = None) -> Optional[dict]:
    """하루 재현. 표본이 30개 미만이면 None. 반환 {"mkt": 일중 등락 %, "recs": {전략키: 일 기록}}."""
    points, tss = _rb_prep(_load_similarity_history(ds).get("points") or [])
    if len(points) < 30:
        return None
    shift = _open_shift_sec(ds)
    slots = list(range(_secs("09:50:00") + shift, _secs("15:19:00") + 1, 60))
    halts = _rb_halt_spans(points)
    singles_all = tuple(RB_SINGLES) + tuple(RB_CB3_EXTRA)
    subs = sorted({s for sp in RB_CONSENSUS.values() for s in sp["subs"]} | set(singles_all) | set(CC1_SUBS) | set(CC2_SUBS) | set(CC3_SUBS) | set(TOP4_SUBS))      # ⭐ 2026-11-17: 조합 1·2위 하위 포함 / 2026-11-18: 조합3 하위 포함
    hists = {s: _rb_sub_hist(s, points, tss, shift, ds) for s in subs}                  # 합의용: 하위 방향은 정지 구간도 계속 갱신(주문만 보류)
    recs = {}
    ref_n = _rb_ref_notional(points, tss, shift)
    if any(RB_RISK.get(k) for k in ("dl", "reent", "streak", "minhold")):          # 리포트 본표: 합의 4종에 위험 관리 5종(합산 한도 포함)
        items = {key: _rb_cons_risk(points, tss, slots, halts, [hists[s] for s in sp["subs"]], int(sp["need"]), RB_CONFIRM_MIN, ref_n)
                 for key, sp in RB_CONSENSUS.items()}
        for key, cm in _rb_port_limit(slots, items, RB_RISK.get("port") or 0, ref_n).items():
            recs[key] = _rb_rec(_rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in cm]))
    else:
        for key, sp in RB_CONSENSUS.items():
            recs[key] = _rb_rec(_rb_run(points, tss, slots, halts, [hists[s] for s in sp["subs"]], int(sp["need"]), RB_CONFIRM_MIN))
    try:        # ⭐ 2026-11-17: 조합 1위(cc1) - 합산 한도 묶음(c7·c11·cmax·cmin)은 리포트 합의 4종이라 여기에 넣지 않고, 위험 관리(합산 한도 제외)만 단독 적용
        _hs_cc = [hists[s] for s in CC1_SUBS]
        if any(RB_RISK.get(k) for k in ("dl", "reent", "streak", "minhold")):
            _sp = V_VARIANTS["cc1"]
            _on = bool(_sp.get("ramp")) and _sp.get("ramp_on", True)
            _cm_cc = _rb_cons_risk(points, tss, slots, halts, _hs_cc, CC1_NEED, RB_CONFIRM_MIN, ref_n, first=_secs(_sp["ramp"][0][0]) + shift if _on else None)[0]
            recs["cc1"] = _rb_rec(_rb_run_changes(points, tss, halts, _rb_ramp(_cm_cc, _sp, shift), {"kind": "ramp"}) if _on
                                 else _rb_run_changes(points, tss, halts, _cm_cc))
        else:
            recs["cc1"] = _rb_rec(_rb_run(points, tss, slots, halts, _hs_cc, CC1_NEED, RB_CONFIRM_MIN))
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} 5종1위 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-17: 조합 2위(cc2) - 조합 1위와 같은 방식(합산 한도 제외, 위험 관리만 단독 적용)
        _hs_cc2 = [hists[s] for s in CC2_SUBS]
        if any(RB_RISK.get(k) for k in ("dl", "reent", "streak", "minhold")):
            _cm_cc2 = _rb_cons_risk(points, tss, slots, halts, _hs_cc2, CC2_NEED, RB_CONFIRM_MIN, ref_n)[0]
            recs["cc2"] = _rb_rec(_rb_run_changes(points, tss, halts, [(t, d, m) for t, d, m in _cm_cc2]))
        else:
            recs["cc2"] = _rb_rec(_rb_run(points, tss, slots, halts, _hs_cc2, CC2_NEED, RB_CONFIRM_MIN))
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} 5종2위 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-18: 조합 3(cc3) - 조합 1·2위와 같은 방식(합산 한도 제외, 위험 관리만 단독 적용)
        _hs_cc3 = [hists[s] for s in CC3_SUBS]
        if any(RB_RISK.get(k) for k in ("dl", "reent", "streak", "minhold")):
            _sp = V_VARIANTS["cc3"]
            _on = bool(_sp.get("ramp")) and _sp.get("ramp_on", True)
            _cm_cc3 = _rb_cons_risk(points, tss, slots, halts, _hs_cc3, CC3_NEED, RB_CONFIRM_MIN, ref_n, first=_secs(_sp["ramp"][0][0]) + shift if _on else None)[0]
            recs["cc3"] = _rb_rec(_rb_run_changes(points, tss, halts, _rb_ramp(_cm_cc3, _sp, shift), {"kind": "ramp"}) if _on
                                 else _rb_run_changes(points, tss, halts, _cm_cc3))
        else:
            recs["cc3"] = _rb_rec(_rb_run(points, tss, slots, halts, _hs_cc3, CC3_NEED, RB_CONFIRM_MIN))
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} 3종1위 재현 실패(무시): {e}")
    try:        # ⭐ 2026-11-23: 4종1위(top4) - 5종1위(cc1)와 같은 방식(합산 한도 제외, 위험 관리만 단독 적용)
        _hs_t4 = [hists[s] for s in TOP4_SUBS]
        if any(RB_RISK.get(k) for k in ("dl", "reent", "streak", "minhold")):
            _sp = V_VARIANTS["top4"]
            _on = bool(_sp.get("ramp")) and _sp.get("ramp_on", True)
            _cm_t4 = _rb_cons_risk(points, tss, slots, halts, _hs_t4, TOP4_NEED, RB_CONFIRM_MIN, ref_n, first=_secs(_sp["ramp"][0][0]) + shift if _on else None)[0]
            recs["top4"] = _rb_rec(_rb_run_changes(points, tss, halts, _rb_ramp(_cm_t4, _sp, shift), {"kind": "ramp"}) if _on
                                 else _rb_run_changes(points, tss, halts, _cm_t4))
        else:
            recs["top4"] = _rb_rec(_rb_run(points, tss, slots, halts, _hs_t4, TOP4_NEED, RB_CONFIRM_MIN))
    except Exception as e:
        logger.warning(f"[리포트통계] {ds} 4종1위 재현 실패(무시): {e}")
    for s in singles_all:
        recs[s] = _rb_rec(_rb_run_changes(points, tss, halts, hists[s]))      # 리포트 execute: 변경 시각 명령만 실행·정지 중 명령은 버림, 단독도 1배(S6 강도 배수 제외)
    # 노출보정초과(리포트 exposure_excess): 일손익 - 롱 보유비중 x 항상롱 손익 - 인버스 보유비중 x 항상인버스 손익(09:50 진입·마감 청산)
    bl = sum(t["pnl"] for t in _rb_run_changes(points, tss, halts, [(slots[0], 1, 1.0)]))
    bi = sum(t["pnl"] for t in _rb_run_changes(points, tss, halts, [(slots[0], -1, 1.0)]))
    for s in singles_all:
        recs[s]["ex"] = round(recs[s]["pnl"] - recs[s]["fl"] * bl - recs[s]["fi"] * bi, 2)
    recs.update(_rb_sw_recs(points, tss, slots, halts, hists, ds, shift))      # ⭐ SW 계열(리포트 v1.13.63)
    out = {"mkt": _rb_day_pct(points), "recs": recs}
    if prior:                                                      # CB3: 오늘 이전 날짜의 하위 전략 손익으로 선정 → 6종 3표 합의
        _pv = _rb_cb3_prev(ds, prior[2] if len(prior) > 2 else None)
        sel = _rb_cb3_select(ds, prior[0], prior[1], prev=_pv)
        if sel and len(sel[0]) + len(sel[1]) + len(sel[2]) >= RB_CB3_NEED:
            upo, dno, both = sel
            act = upo + dno + both
            dn_idx = [j for j, k in enumerate(act) if k in dno]
            recs["cb3"] = _rb_rec(_rb_run(points, tss, slots, halts, [hists[k] for k in act], RB_CB3_NEED, RB_CONFIRM_MIN,
                                          dn_idx=dn_idx, above=_rb_above_open_fn(points)))
            _tv = (len(set(act) - set(_pv[0] + _pv[1] + _pv[2])) if _pv else None)     # 교체 수(직전 선정 대비)
            out["cb3sel"] = {"up": upo, "dn": dno, "both": both, "act": act, "chg": _tv}
            logger.info(f"[CB3] {ds} 선정 교체 {_tv if _tv is not None else '-'}종 · 양쪽 {len(both)}종({'+'.join(both) or '없음'})")
    return out


def _rb_reset_beta_caches() -> None:
    """β 캐시(A8 / A7a / 그 밖의 g_beta)를 비운다. 리포트 기준 재현과 실매매가 같은 캐시를 섞어 쓰지 않게 하는 용도."""
    try:
        _a8_beta_cache["key"], _a8_beta_cache["beta"] = None, None
        _a7a_beta_cache["key"], _a7a_beta_cache["val"] = None, None
        _g_beta_cache.clear()
    except Exception as e:
        logger.debug(f"[리포트통계] β 캐시 초기화 실패(무시): {e}")


def _rb_replay_day(ds: str, prior: Optional[tuple] = None) -> Optional[dict]:
    """하루 재현. β·XF 임계가 보는 '지난 날짜'를 RB_DATA_START 이후로 제한하려고 _a8_prior_days 를 재현 동안만 바꿔 끼운다
    (β 캐시 키에 날짜 목록이 들어 있어 실매매 캐시와 섞이지 않는다. 장중엔 돌지 않으므로 실매매와 겹치지 않는다)."""
    with _rb_swap_lock:
        orig = globals()["_a8_prior_days"]
        orig_load = globals()["_load_similarity_history"]
        gaps = {n: globals()[n] for n in RB_GAP_HOLD_NAMES}
        orig_skip = globals()["A8_GRID_SKIP_STALE"]
        _rb_reset_beta_caches()                      # 실매매가 만든 β 캐시를 재현이 재사용하지 않도록 비운다(키가 같아질 수 있음)
        globals()["A8_GRID_SKIP_STALE"] = True       # 리포트 격자 규칙(stale 지수 표본 제외) - 재현 동안에만
        globals()["_a8_prior_days"] = lambda today_str: [d for d in orig(today_str) if d >= RB_DATA_START]

        def _load_rb(d):                             # β·XF 임계가 읽는 지난 날짜 이력은 09:01 이전 표본을 뺀 자료(리포트 규칙)
            doc = dict(orig_load(d))
            doc["points"] = _rb_mark_ratio_stale([p for p in (doc.get("points") or []) if _secs(p["t"]) >= _secs("09:01:00")])
            return doc
        globals()["_load_similarity_history"] = _load_rb
        for n in RB_GAP_HOLD_NAMES:
            globals()[n] = 0                         # 리포트: 표본 공백 보류 미사용(분 격자는 이전 값으로 채움)
        try:
            return _rb_replay_day_impl(ds, prior)
        finally:
            globals()["_a8_prior_days"] = orig
            globals()["_load_similarity_history"] = orig_load
            globals().update(gaps)
            globals()["A8_GRID_SKIP_STALE"] = orig_skip
            _rb_reset_beta_caches()                  # 재현용 β 가 실매매 캐시에 남지 않게 비운다


def _rb_history_dates() -> list:
    out = set()
    try:
        for name in os.listdir(DAY_DIR):
            if name.startswith(INTRADAY_SIMILARITY_HISTORY_PREFIX) and name.endswith((".json", ".jsonl")):
                ds = name[len(INTRADAY_SIMILARITY_HISTORY_PREFIX):].rsplit(".json", 1)[0]
                if len(ds) == 10 and ds >= RB_DATA_START:
                    out.add(ds)
    except Exception as e:
        logger.warning(f"[리포트통계] 이력 폴더 읽기 실패: {e}")
    return sorted(out)


def _rb_load() -> Optional[dict]:
    try:
        mt = os.path.getmtime(RB_STATS_FILE)
    except OSError:
        return None
    if _rb_state["data"] is None or mt != _rb_state["mtime"]:
        try:
            with open(RB_STATS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            _rb_state["data"] = raw if isinstance(raw, dict) and isinstance(raw.get("days"), dict) else None
            _rb_state["mtime"] = mt
        except Exception as e:
            logger.warning(f"[리포트통계] 파일 읽기 실패(무시): {e}")
            return None
    return _rb_state["data"]


def _rb_refresh(force: bool = False) -> dict:
    """빠진/바뀐 날짜만 다시 계산해 저장한다. 오늘은 RB_REFRESH_AFTER 이후에만 계산(장중 표본은 미완성). 반환: 요약 dict."""
    now = datetime.now(KST)
    today = now.date().isoformat()
    today_ready = _secs(now.strftime("%H:%M:%S")) >= _secs(RB_REFRESH_AFTER)
    sig = _rb_sig()
    old = _rb_load() or {}
    same = (old.get("sig") == sig) and not force
    days = dict(old.get("days") or {}) if same else {}
    mkt = dict(old.get("mkt") or {}) if same else {}
    cb3sel = dict(old.get("cb3sel") or {}) if same else {}
    done, skipped, failed = [], [], []
    for ds in _rb_history_dates():
        if ds == today and not today_ready:
            skipped.append(ds)
            continue
        if ds in days and ds in mkt:
            continue
        if _rb_state["running"] and not force and is_trading_day(datetime.now(KST).date()) \
                and _secs(RB_BLACKOUT_FROM) <= _secs(datetime.now(KST).strftime("%H:%M:%S")) < _secs(RB_REFRESH_AFTER):
            # 재현은 모듈 전역값(A8_GRID_SKIP_STALE·공백 보류 등)을 잠시 바꿔 끼우므로 장 시작 전에 시작한 계산이
            # 장중까지 이어지면 실매매 판정에 섞일 수 있다 → 남은 날짜는 다음 주기로 미룬다
            skipped.append(ds)
            continue
        for later in [d for d in days if d > ds]:      # 중간 날짜를 뒤늦게 채우면 그 이후 날짜의 CB3 선정이 바뀌므로 이후 날짜를 지우고 순서대로 다시 계산
            days.pop(later, None)
            mkt.pop(later, None)
            cb3sel.pop(later, None)
        try:
            res = _rb_replay_day(ds, (days, mkt, cb3sel))
        except Exception as e:
            logger.warning(f"[리포트통계] {ds} 재현 실패(무시): {e}")
            failed.append(ds)
            continue
        if res is None:
            skipped.append(ds)
            continue
        days[ds] = res["recs"]
        if res["mkt"] is not None:
            mkt[ds] = res["mkt"]
        if res.get("cb3sel"):
            cb3sel[ds] = res["cb3sel"]
        else:
            cb3sel.pop(ds, None)
        done.append(ds)
    if done or not same:
        nxt = None
        try:                                                       # 다음 거래일용 CB3 선정(마지막 날짜까지의 자료 사용)
            _pv = _rb_cb3_prev(None, cb3sel)
            ns = _rb_cb3_select(None, days, mkt, prev=_pv)
            if ns and days and len(ns[0]) + len(ns[1]) + len(ns[2]) >= RB_CB3_NEED:
                nxt = {"after": max(days), "up": ns[0], "dn": ns[1], "both": ns[2], "act": ns[0] + ns[1] + ns[2],
                       "chg": (len(set(ns[0] + ns[1] + ns[2]) - set(_pv[0] + _pv[1] + _pv[2])) if _pv else None)}
        except Exception as e:
            logger.warning(f"[리포트통계] CB3 다음 거래일 선정 실패(무시): {e}")
        _atomic_write_json(RB_STATS_FILE, {"ver": RB_VERSION, "sig": sig, "updated": now.strftime("%Y-%m-%d %H:%M:%S"),
                                         "days": days, "mkt": mkt, "cb3sel": cb3sel, "cb3next": nxt}, ensure_ascii=False)
        _rb_state["data"], _rb_state["mtime"] = None, None
    logger.info(f"[리포트통계] 갱신 완료 - 새로 계산 {len(done)}일{(' (' + done[0] + '~' + done[-1] + ')') if done else ''}, 보류 {len(skipped)}일, 실패 {len(failed)}일, 누적 {len(days)}일")
    return {"done": done, "skipped": skipped, "failed": failed, "total_days": len(days)}


def _rb_refresh_safe() -> None:
    if _rb_state["running"]:
        return
    _rb_state["running"] = True
    try:
        try:
            _bg_set_low_priority()
        except Exception:
            pass
        _rb_refresh()
        _rb_state["done_date"] = datetime.now(KST).date().isoformat()
        _rb_state["done_sig"] = _rb_sig()
    except Exception as e:
        logger.warning(f"[리포트통계] 갱신 실패(다음 주기에 재시도): {e}")
    finally:
        _rb_state["running"] = False


def _rb_tick(kis=None) -> None:
    """하우스키핑 루프에서 호출. 장중이 아니고 오늘 아직 안 돌렸으면 백그라운드 스레드로 갱신(시작 직후엔 빠진 날짜 보충)."""
    if _rb_state["running"] or time.time() - _rb_state["last_try"] < RB_REFRESH_RETRY_SEC:
        return
    now = datetime.now(KST)
    nows = _secs(now.strftime("%H:%M:%S"))
    if is_trading_day(now.date()) and _secs(RB_BLACKOUT_FROM) <= nows < _secs(RB_REFRESH_AFTER):
        return
    if _rb_state["done_date"] == now.date().isoformat() and _rb_state["done_sig"] == _rb_sig() and not (nows >= _secs(RB_REFRESH_AFTER) and _rb_state.get("post_close") != now.date().isoformat()):
        return
    _rb_state["last_try"] = time.time()
    if nows >= _secs(RB_REFRESH_AFTER):
        _rb_state["post_close"] = now.date().isoformat()
    threading.Thread(target=_rb_refresh_safe, name="rb-refresh", daemon=True).start()


def _rb_period_stats(rb: dict, key: str) -> Optional[dict]:
    """한 전략의 전체/상승일/하락일 통계(리포트 '구간별' 표와 같은 정의). 기록이 없으면 None.
    승률 = 이익 거래 건수 ÷ 손익이 난 거래 건수 x 100 (리포트 win_rate_qty 와 같은 건수 기준, 손익 0 제외).
    승-패 = 거래 건수 기준(승 > 0, 패 < 0). win_rate_n = 건수 기준 승률(참고)."""
    days, mkt = rb.get("days") or {}, rb.get("mkt") or {}
    recs = [(d, days[d][key]) for d in sorted(days) if isinstance(days[d], dict) and key in days[d]]
    if not recs:
        return None
    per = {b: {"pnl": 0.0, "days": 0, "plus": 0, "wins": 0, "losses": 0, "wq": 0, "tq": 0, "trades": 0, "long": 0.0, "inv": 0.0} for b in ("all", "up", "down")}
    for d, x in recs:
        pct = mkt.get(d)
        for b in ["all"] + ([] if pct is None else ["up" if pct > 0 else "down"]):
            a = per[b]
            a["pnl"] += x.get("pnl", 0)
            a["days"] += 1
            a["plus"] += 1 if x.get("pnl", 0) > 0 else 0
            a["wins"] += x.get("wins", 0)
            a["losses"] += x.get("losses", 0)
            a["wq"] += x.get("wq", 0)
            a["tq"] += x.get("tq", 0)
            a["trades"] += x.get("trades", 0)
            a["long"] += x.get("long", 0)
            a["inv"] += x.get("inv", 0)
    out = {}
    for b, a in per.items():
        w, l = a["wins"], a["losses"]
        out[b] = {"pnl": round(a["pnl"]), "days": a["days"], "plus": a["plus"], "wins": w, "losses": l, "trades": a["trades"],
                  "win_rate": round(w / (w + l) * 100, 1) if (w + l) > 0 else None,      # ⭐ 수정: 건수 기준(수량 가중은 인버스 주식 수가 커서 왜곡됨)
                  "win_rate_n": round(w / (w + l) * 100, 1) if (w + l) > 0 else None,
                  "long_pnl": round(a["long"]), "inv_pnl": round(a["inv"])}
    out["first"], out["last"] = recs[0][0], recs[-1][0]
    return out


def _rb_attach_rows(rows: list, total: Optional[dict], date_str: str) -> None:
    """전략별 ud / days_total / days_plus / cum_trades / cum_win_rate 를 리포트 기준 값으로 바꾼다(기록이 있는 전략만).
    원장 기준 값은 row["ud_live"], row["live_stats"] 로 남긴다. 종합 행(total)은 실매매 합산 그대로(ud.basis="live").
    ud.*.win_rate 는 리포트 정의(건수 기준), win_rate_n 은 같은 값(참고용)."""
    rb = _rb_load()
    if isinstance(total, dict) and isinstance(total.get("ud"), dict):
        total["ud"]["basis"] = "live"
    if not rb or not rb.get("days"):
        return
    stale = rb.get("sig") != _rb_sig()
    mkt = rb.get("mkt") or {}
    cnt = {"up": sum(1 for d in rb["days"] if (mkt.get(d) or 0) > 0), "down": sum(1 for d in rb["days"] if d in mkt and mkt[d] <= 0)}
    for r in rows:
        ps = _rb_period_stats(rb, r["key"])
        if not ps:
            continue
        r["ud_live"] = r.get("ud")
        r["live_stats"] = {"days_total": r.get("days_total"), "days_plus": r.get("days_plus"),
                           "cum_trades": r.get("cum_trades"), "cum_win_rate": r.get("cum_win_rate")}
        r["ud"] = {b: {k: v for k, v in ps[b].items() if k not in ("trades", "long_pnl", "inv_pnl")} for b in ("up", "down", "all")}
        r["ud_basis"] = "report"
        r["days_total"], r["days_plus"], r["cum_trades"] = ps["all"]["days"], ps["all"]["plus"], ps["all"]["trades"]
        r["cum_win_rate"] = ps["all"]["win_rate"]
        r["rb"] = {"ver": rb.get("ver"), "updated": rb.get("updated"), "first": ps["first"], "last": ps["last"], "stale": stale,
                   "long_pnl": ps["all"]["long_pnl"], "inv_pnl": ps["all"]["inv_pnl"], "mkt": dict(cnt)}


def _rb_cli(argv: list) -> int:
    """--rb-refresh [--force]: 리포트 기준 통계 갱신 / --rb-check: report_basis_reference.json(리포트 수치)과 대조."""
    cmd = argv[0]
    if cmd == "--rb-refresh":
        res = _rb_refresh(force="--force" in argv)
        print(f"완료: 새로 {len(res['done'])}일, 보류 {len(res['skipped'])}일, 실패 {len(res['failed'])}일, 누적 {res['total_days']}일 → {RB_STATS_FILE}")
        return 0
    if cmd == "--rb-check":
        rb = _rb_load()
        if not rb:
            print("strategy_report_stats.json 이 없습니다. 먼저 --rb-refresh 를 실행하세요.")
            return 1
        try:
            with open(RB_REFERENCE_FILE, "r", encoding="utf-8") as f:
                ref = json.load(f)["strategies"]
        except Exception as e:
            print(f"리포트 기준 파일 읽기 실패({RB_REFERENCE_FILE}): {e}")
            return 1
        bad_total = 0
        for k, v in ref.items():
            ok = 0
            mism = []
            sum_rb = sum_rp = 0.0
            tr_rb = tr_rp = w_rb = w_rp = l_rb = l_rp = 0
            for ds, rd in sorted(v["days"].items()):
                x = (rb["days"].get(ds) or {}).get(k)
                if x is None:
                    mism.append(f"{ds[5:]} 계산 없음")
                    continue
                sum_rb += x["pnl"]; sum_rp += rd["pnl"]
                tr_rb += x["trades"]; tr_rp += rd["trades"]; w_rb += x["wins"]; w_rp += rd["wins"]; l_rb += x["losses"]; l_rp += rd["losses"]
                same_cls = (rb.get("mkt", {}).get(ds, 0) > 0) == (rd["pct"] > 0)
                if abs(x["pnl"] - rd["pnl"]) <= 5 and x["trades"] == rd["trades"] and x["wins"] == rd["wins"] and same_cls:
                    ok += 1
                else:
                    mism.append(f"{ds[5:]} 손익 {x['pnl']:+,.0f}/{rd['pnl']:+,.0f} 거래 {x['trades']}/{rd['trades']} 승 {x['wins']}/{rd['wins']}" + ("" if same_cls else " 상승/하락 구분 다름"))
            ps = _rb_period_stats(rb, k) or {}
            per_bad = []
            for nm, b in (("전체", "all"), ("상승일", "up"), ("하락일", "down")):
                rp, x = v.get("periods", {}).get(nm), ps.get(b)
                if rp and x and not (abs(x["pnl"] - rp["pnl"]) <= 5 and x["days"] == rp["days"] and x["trades"] == rp["trades"]
                                     and x["win_rate"] is not None and abs(x["win_rate"] - rp["win_rate"]) < 0.51 and str(x["plus"]) + "/" + str(x["days"]) == rp["plus"]):
                    per_bad.append(f"{nm}: 손익 {x['pnl']:+,}/{rp['pnl']:+,.0f} 일 {x['days']}/{rp['days']} 플러스 {x['plus']}/{rp['plus']} 거래 {x['trades']}/{rp['trades']} 승률 {x['win_rate']}/{rp['win_rate']}")
            if per_bad:
                mism.extend("구간표 " + m for m in per_bad)
            if mism:
                bad_total += 1
            print(f"[{k}] 일치 {ok}/{len(v['days'])}일 | 총손익 {sum_rb:+,.0f} (리포트 {sum_rp:+,.0f}) | 거래 {tr_rb} ({tr_rp}) | 승-패 {w_rb}-{l_rb} ({w_rp}-{l_rp})")
            for m in mism[:6]:
                print("     - " + m)
            if len(mism) > 6:
                print(f"     ... 외 {len(mism) - 6}일")
        print("전체 일치" if bad_total == 0 else f"불일치 전략 {bad_total}개 - 위 날짜의 표본 이력/규칙을 확인하세요(리포트 거래내역 CSV 와 비교)")
        return 0 if bad_total == 0 else 2
    if cmd == "--rb-day":
        ds = argv[1] if len(argv) > 1 else ""
        key = argv[2] if len(argv) > 2 else "c7"
        raw_pts = _load_similarity_history(ds).get("points") or []
        secs_ = sorted(_secs(p["t"]) % 60 for p in raw_pts if p.get("t"))
        if secs_:
            print(f"원본 표본 {len(raw_pts)}개, 초(분 안) 분포 최소 {secs_[0]} / 중앙 {secs_[len(secs_) // 2]} / 최대 {secs_[-1]}, 같은 분 중복 {len(raw_pts) - len({_secs(p['t']) // 60 for p in raw_pts if p.get('t')})}개")
        pts, tss = _rb_prep(raw_pts)
        if len(pts) < 30:
            print(f"{ds}: 표본 부족({len(pts)}개)")
            return 1
        for fld in ("idx", "k200", "inv"):
            vv = [(p["t"], _rb_f(p.get(fld))) for p in pts if (_rb_f(p.get(fld)) or 0) > 0]
            if vv:
                print(f"{fld}: 첫 {vv[0][0]} {vv[0][1]:,.2f} → 끝 {vv[-1][0]} {vv[-1][1]:,.2f} ({(vv[-1][1] / vv[0][1] - 1) * 100:+.2f}%)")
        print(f"표본 {len(pts)}개 {pts[0]['t']}~{pts[-1]['t']} / 정지 의심 구간 {[(_b8b_hms(a), _b8b_hms(b) if b else None) for a, b in _rb_halt_spans(pts)]}")
        res = _rb_replay_day(ds)
        rec = (res or {}).get("recs", {}).get(key)
        if not rec:
            print(f"{key}: 기록 없음")
            return 1
        print(f"[{key}] 손익 {rec['pnl']:+,.0f} 거래 {rec['trades']} 승-패 {rec['wins']}-{rec['losses']} 롱 {rec['long']:+,.0f} 인버스 {rec['inv']:+,.0f}")
        for d, a, b, q, p in rec["tr"]:
            print(f"   {'롱' if d == 'L' else '인버스'} {a} → {b}  {q}주  {p:+,}")
        return 0
    print("사용법: --rb-refresh [--force] | --rb-check | --rb-day YYYY-MM-DD [전략키]")
    return 1


def _push_strategy_summary(prices: Optional[dict] = None) -> None:
    if _dashboard_recently_failed("push_summary"):             # ⭐ v5.27: 대시보드 장애 중 호출마다 3초씩 막지 않는다
        return
    try:
        requests.post(DASHBOARD_STRATEGY_SUMMARY_URL, json=_build_strategy_summary(prices),
                      headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
    except Exception as e:
        _mark_dashboard_failed("push_summary")
        logger.debug(f"[원장] 수익현황 대시보드 전송 실패(무시): {e}")


def _price_of(kis, symbol: str):
    sym_key = "kospi200" if symbol == KOSPI200_SYMBOL else "inverse"
    px = _last_prices.get(sym_key)
    if px:
        return px
    try:
        out = (_get_price_quick(kis, symbol).get("output", {}) or {})
        px = float(out.get("stck_prpr", 0)) or None
        if px:
            _last_prices[sym_key] = px
        return px
    except Exception as e:
        logger.debug(f"현재가 조회 실패(무시): {e}")
        return None


LIMIT_COUNT_ACCOUNT_HOLDINGS = True   # ⭐ v5.25: 보유한도 계산에 원장 밖 계좌 보유분(수동 매수/미확인 체결)도 포함


def _total_exposure_krw(kis, ledger: dict, fallback_px: float) -> float:
    """⭐ v5.25: 전 전략 합계 노출금액. 종목별 현재가를 쓰고(모르면 원장 평균단가로 추정+경고), 원장 수량 외에
    미확정 매수 잔량·접수 불명 매수·원장 밖 계좌 보유분(LIMIT_COUNT_ACCOUNT_HOLDINGS)도 더한다."""
    pend_rem = {"kospi200": 0, "inverse": 0}
    for p in (ledger.get("pending") or []):
        if p.get("side") == "buy" and p.get("sym_key") in pend_rem:
            pend_rem[p["sym_key"]] += max(0, int(p.get("qty") or 0) - int(p.get("recorded") or 0))
    exposure = 0.0
    for sym_key, symbol in (("kospi200", KOSPI200_SYMBOL), ("inverse", INVERSE_SYMBOL)):
        led_qty = sum(ledger["strategies"][k][sym_key]["qty"] for k in ALL_LEDGER_KEYS)
        led_cost = sum(ledger["strategies"][k][sym_key]["cost"] for k in ALL_LEDGER_KEYS)
        qty_total = led_qty
        if LIMIT_COUNT_ACCOUNT_HOLDINGS and not DRY_RUN:
            try:
                qty_total = max(led_qty, get_holding_qty(kis, symbol))
            except Exception as e:
                logger.warning(f"[보유한도] {symbol} 계좌 보유 조회 실패 - 원장 수량만 사용: {e}")
        with _ambig_lock:
            rec = _ambig_buys.get(symbol) or {}
        counted = rec.get("found") and LIMIT_COUNT_ACCOUNT_HOLDINGS and not DRY_RUN      # 계좌 보유분에 이미 포함
        ambig_q = 0 if counted else int(rec.get("qty") or 0)
        qty_total += pend_rem[sym_key] + ambig_q
        if qty_total <= 0:
            continue
        px_i = _price_of(kis, symbol)
        if not px_i:
            if led_qty > 0 and led_cost > 0:
                px_i = led_cost / led_qty
                logger.warning(f"[보유한도] {symbol} 현재가 조회 실패 - 원장 평균단가 {px_i:,.0f}원으로 노출 추정")
            else:
                px_i = fallback_px
                logger.warning(f"[보유한도] {symbol} 현재가/원가를 몰라 대상 종목 가격({fallback_px:,.0f}원)으로 노출 추정 - 한도 판정이 부정확할 수 있음")
        exposure += qty_total * px_i
    return exposure


def _cap_by_amount(kis, symbol: str, qty: int, name: str, ledger: Optional[dict], key: Optional[str]) -> int:
    """기준가로 정한 수량을 현재가에 맞춰 줄인다: 보유 원가 + 이번 매수액 <= 목표수량 x 기준가. 매수만 줄이고 매도는 하지 않는다."""
    if INVEST_KRW <= 0 or qty <= 0:
        return qty
    sym_key = "kospi200" if symbol == KOSPI200_SYMBOL else "inverse"
    px = _virtual_price(kis, symbol)
    if not px:
        logger.warning(f"[{name}] {symbol} 현재가를 알 수 없어 투자금 한도 확인 불가 - 매수 보류")
        return 0
    ref = _virtual_ref_prices().get(sym_key) or px
    pos = ((ledger or {}).get("strategies", {}).get(key) or {}).get(sym_key) or {}
    held, cost = pos.get("qty") or 0, pos.get("cost") or 0.0
    room = min((held + qty) * ref, INVEST_KRW * MAX_ENTRY_MULT) - cost
    cap = max(min(qty, int(room // px)), 0)
    if cap < qty:
        logger.info(f"[{name}] {symbol} 현재가 {px:,.0f}원 기준 투자금 한도 - {qty}주 → {cap}주")
    return cap


def _clamp_buy_qty(kis, symbol: str, qty: int, name: str, ledger: Optional[dict] = None, key: Optional[str] = None) -> int:
    """주문 전에 (1) 전 전략 합계 보유금액 한도(MAX_TOTAL_POSITION_KRW) (2) 매수가능 수량을 확인해
    넘치면 줄이고(0이면 건너뛰고) 알림을 보낸다. 조회 실패 시에는 원래 수량으로 진행한다.
    ⭐ v5.25: 한도 계산은 종목별 현재가 + 미확정/접수 불명 매수 + 원장 밖 계좌 보유분 포함(_total_exposure_krw)."""
    qty = _cap_by_amount(kis, symbol, qty, name, ledger, key)
    if qty <= 0 or _virt_on():
        return qty
    if MAX_TOTAL_POSITION_KRW > 0 and ledger is not None:
        px = _price_of(kis, symbol) or _last_prices.get("kospi200" if symbol == KOSPI200_SYMBOL else "inverse")
        if not px:
            # fail-closed: 총 보유한도가 설정돼 있는데 가격을 전혀 모르면 검사를 건너뛰지 않고 매수를 보류한다
            msg = f"{name} {symbol} 현재가를 알 수 없어 총 보유한도({MAX_TOTAL_POSITION_KRW:,}원) 검사 불가 - 매수 보류"
            logger.warning(f"[{name}] {msg}")
            notify_alert("warning", msg)
            return 0
        else:
            exposure = _total_exposure_krw(kis, ledger, px)
            room = MAX_TOTAL_POSITION_KRW - exposure
            cap_qty = int(room // px) if room > 0 else 0
            if cap_qty < qty:
                msg = (f"{name} {symbol} 총 보유한도({MAX_TOTAL_POSITION_KRW:,}원, 현재 노출 약 {exposure:,.0f}원) 초과 - "
                       + ("매수 건너뜀" if cap_qty <= 0 else f"{cap_qty}주로 축소"))
                logger.warning(f"[{name}] {msg}")
                notify_alert("warning", msg)
                qty = max(cap_qty, 0)
                if qty <= 0:
                    return 0
    if DRY_RUN:
        return qty
    try:
        o = get_orderable_qty(kis, symbol, ord_dvsn="01")
        mx = int(o.qty)
        px = _last_prices.get("kospi200" if symbol == KOSPI200_SYMBOL else "inverse")
        if mx <= 0 and o.amount > 0 and px:
            mx = int(o.amount // px)
        if mx >= qty:
            return qty
        msg = f"{name} {symbol} 매수가능 {mx}주 < 목표 {qty}주 - " + ("매수 건너뜀" if mx <= 0 else f"{mx}주로 축소")
        logger.warning(f"[{name}] {msg}")
        notify_alert("warning", msg)
        return max(mx, 0)
    except Exception as e:
        logger.warning(f"[{name}] 매수가능 조회 실패 - 원래 수량({qty}주)으로 진행: {e}")
        notify_alert("warning", f"{name} {symbol} 매수가능 조회 실패 - 원래 수량 {qty}주로 진행(증거금 부족 시 거절될 수 있음)")
        return qty


def _register_pending(ledger: dict, key: str, sym_key: str, side: str, res: dict) -> None:
    """체결 미확인 주문을 '미확정 주문'으로 원장에 등록한다. 부분체결분은 즉시 원장에 반영한다.
    이후 체크마다 _settle_pending_orders()가 나머지를 정산하고, 그동안 신규 매매는 보류된다."""
    name = STRATEGY_NAME[key]
    odno = res.get("odno")
    qty = int(res.get("qty") or 0)
    fq = min(int(res.get("filled_qty") or 0), qty) if qty else int(res.get("filled_qty") or 0)
    price = res.get("avg_price") or res.get("price") or _last_prices.get(sym_key)
    if fq > 0 and price:
        if side == "buy":
            _ledger_buy(ledger, key, sym_key, fq, price)
        else:
            _ledger_sell(ledger, key, sym_key, fq, price)
        _last_prices[sym_key] = price
    else:
        fq = 0
    if not odno:
        logger.error(f"[원장] {name} {sym_key} {side} {qty}주 체결 미확인 + 주문번호 없음 - 추적 불가(수동 확인 필요)")
        notify_alert("error", f"{name} {sym_key} {side} {qty}주 체결 미확인, 추적 불가 - 수동 확인 필요")
        _save_strategy_ledger(ledger)
        return
    ledger.setdefault("pending", []).append({"odno": odno, "key": key, "sym_key": sym_key, "side": side,
                                             "qty": qty, "recorded": fq, "price": price, "ts": time.time()})
    _save_strategy_ledger(ledger)
    logger.warning(f"[원장] {name} {sym_key} {side} {qty}주 미확정 등록(주문 {odno}, 부분체결 {fq}주 반영) - 확정 전까지 신규 매매 보류")
    notify_alert("warning", f"{name} {sym_key} {side} {qty}주 체결 미확인(부분체결 {fq}주) - 확정될 때까지 신규 매매 보류")


def _settle_pending_orders(kis) -> int:
    """미확정 주문을 정산하고 접수 불명 매도를 판정한다. 남은 미확정 건수를 돌려준다."""
    left = _settle_pending_list(kis)
    _resolve_unsure_sells(kis)
    return left


def _settle_pending_list(kis) -> int:
    """미확정 주문을 다시 조회해 새로 체결된 수량을 원장에 반영한다. 남은 미확정 건수를 돌려준다."""
    if DRY_RUN:
        return 0
    ledger = _load_strategy_ledger()
    pend = ledger.get("pending") or []
    if not pend:
        return 0
    remaining, changed = [], False
    for p in pend:
        key, sym_key, side = p.get("key"), p.get("sym_key"), p.get("side")
        if key not in ALL_LEDGER_KEYS or sym_key not in ("kospi200", "inverse"):
            changed = True
            continue
        try:
            r = kis.check_order_filled(p["odno"], retries=1)
        except Exception as e:
            logger.warning(f"[원장] 미확정 주문 {p['odno']} 조회 실패(다음 체크에 재시도): {e}")
            remaining.append(p)
            continue
        fq = int(r.get("filled_qty") or 0)
        delta = fq - int(p.get("recorded") or 0)
        if delta > 0:
            price = r.get("avg_price") or p.get("price") or _last_prices.get(sym_key)
            if not price:
                logger.error(f"[원장] 미확정 주문 {p['odno']} 체결가를 알 수 없어 반영 보류")
                remaining.append(p)
                continue
            if side == "buy":
                _ledger_buy(ledger, key, sym_key, delta, price)
            else:
                _ledger_sell(ledger, key, sym_key, delta, price)
            _last_prices[sym_key] = price
            p["recorded"] = fq
            changed = True
            logger.info(f"[원장] 미확정 주문 {p['odno']} 추가 체결 {delta}주 반영({STRATEGY_NAME[key]} {sym_key} {side} @ {price:,.0f})")
        if r.get("filled") or r.get("status") == "filled":
            changed = True
            logger.info(f"[원장] 미확정 주문 {p['odno']} 전량 체결 확인 - 정산 완료")
            continue
        if r.get("closed"):
            # ⭐ 패치: 취소/거부로 끝난 주문은 더 체결될 수 없다. 체결분(fq)은 위에서 이미 원장에 반영했으므로
            # 추적을 해제한다(기존엔 PENDING_MAX_AGE_SEC 동안 남아 모든 신규 매매를 막았다).
            changed = True
            logger.warning(f"[원장] 미확정 주문 {p['odno']} 취소/거부로 종료 - 체결 {fq}/{p.get('qty')}주만 반영하고 추적 해제"
                           f"({STRATEGY_NAME[key]} {sym_key} {side})")
            continue
        age = time.time() - float(p.get("ts") or 0)
        if age > PENDING_MAX_AGE_SEC:
            changed = True
            logger.error(f"[원장] 미확정 주문 {p['odno']} {int(age)}초 경과, 체결 {fq}/{p.get('qty')}주 - 추적 포기(수동 확인)")
            notify_alert("error", f"미확정 주문 {p['odno']}({STRATEGY_NAME[key]} {sym_key} {side}) {int(age // 60)}분 경과 - 수동 확인 필요")
            continue
        remaining.append(p)
    if changed or len(remaining) != len(pend):
        ledger["pending"] = remaining
        _save_strategy_ledger(ledger)
    return len(remaining)


def _agree_count(signals: dict, direction: str, voters=None, allowed_keys=None) -> tuple:
    """개인/외국인/기관 3주체 중 이번 체크 신호가 direction(up/down)과 같은 주체 수와 전체 주체 수를 돌려준다.
    측정중/flat/필드없음(None)인 주체는 같은 방향으로 세지 않는다.
    ⭐ v5.27: allowed_keys(유사도 임계값 게이트)가 주어지면 그 밖의 주체는 같은 방향이어도 세지 않는다(다수결 표결과 동일 기준)."""
    voters = voters or VOTER_KEYS
    total = len(voters)
    agree = sum(1 for k in voters
                if (allowed_keys is None or k in allowed_keys) and signals.get(k) and signals[k][2] == direction)
    return agree, total


def _qty_weight_for(cfg: dict, signals: dict, direction: str, voters=None, allowed_keys=None) -> tuple:
    """⭐ 2026-09-24 신규: 수량가중 옵션. (수량 비율, 로그용 설명)을 돌려준다.
    qty_weight=off(기본)이면 (1.0, "") - 종전과 완전히 동일. agree_count이면
    (QTY_WEIGHT_RATIO_BY_AGREE[같은 방향 주체 수], 설명)."""
    if cfg.get("qty_weight") != QTY_WEIGHT_AGREE:
        return 1.0, ""
    agree, total = _agree_count(signals, direction, voters, allowed_keys)
    if agree <= 0 or total <= 0:
        return 1.0, ""       # 정상 흐름에선 발생하지 않음(신호 방향 주체가 최소 1개) - 안전하게 기본수량
    ratio = QTY_WEIGHT_RATIO_BY_AGREE.get(agree, 1.0)
    return ratio, f" [수량가중: {agree}/{total}주체 같은 방향 → 설정수량×{ratio:.0%}]"


def _weighted_qty(base_qty: int, ratio: float) -> int:
    """설정수량(base_qty)에 배율을 곱해 반올림한다. 배율이 1.0이면 그대로, 설정수량이 1주 이상이면
    반올림 결과가 0이어도 최소 1주(신호가 있는데 매매가 통째로 사라지지 않도록)."""
    if base_qty <= 0:
        return 0
    if ratio == 1.0:
        return int(base_qty)
    return max(1, int(base_qty * ratio + 0.5))


def _run_strategy_trade(kis, key: str, direction: str, prev_value, current_value, mode: str,
                        qty_ratio: float = 1.0, weight_desc: str = "", no_trim: bool = False,
                        sell_only: bool = False) -> None:
    """한 투자주체 전략의 신호(up/down)를 실제 매매로 옮긴다. 다른 전략의 몫은 건드리지 않는다.
    "목표 보유수량" 방식:
      - KODEX200 신호: 자기 인버스 전량매도 → 자기 KODEX200 보유를 get_trade_qty주에 맞춤(부족분만 매수/초과분만 매도)
      - 인버스 신호:   자기 KODEX200 전량매도 → 자기 인버스 보유를 get_trade_qty주에 맞춤
    같은 신호가 반복돼도 보유가 목표를 넘지 않고(누적 없음), 이미 목표면 주문하지 않는다.
    ⭐ 2026-09-24: qty_ratio(≠1.0)가 오면 목표 보유수량을 get_trade_qty × qty_ratio(반올림, 최소 1주)로 바꾼다
    (수량가중 옵션: 같은 방향 1개 ×100%, 2개 ×200%, 3개 ×300%).
    ⭐ no_trim=True(수량가중 사용 시)면 같은 종목 보유가 목표를 넘어도 줄이지 않는다 - 매도는 반대 종목으로
    바뀔 때(위 "자기 인버스/KODEX200 전량매도" 단계)만 일어나고, 같은 방향에선 부족분만 추가 매수한다.
    매수 직전에 보유한도/주문가능 수량을 확인해 넘치면 줄이거나 건너뛴다.
    ⭐ 체결이 확인되지 않은 단계가 생기면 남은 단계는 진행하지 않는다(상태가 불확실한 채로 반대편을 사지 않도록).
    그 주문은 '미확정 주문'으로 등록돼 이후 체크에서 정산된다.
    ⭐ sell_only=True(손실한도 도달 시): 반대 종목 청산만 하고 신규 매수/목표 조정은 하지 않는다(B8b/A10b/S4와 동일하게 청산만 허용)."""
    name = STRATEGY_NAME[key]
    tag = f"[{name}]"
    dir_txt = "증가" if direction == "up" else "감소"
    buy_kospi200 = (direction == "up") if mode == TRADE_DIRECTION_FOLLOW else (direction == "down")
    ledger = _load_strategy_ledger()
    if _mirror_on(key, ledger):                  # ⭐ 2026-12-06: 거울매매 - 매수 종목을 반대로(자기 반대 종목 청산 → 신호 종목 목표 보유)
        buy_kospi200 = not buy_kospi200
        logger.info(f"[{name}] 거울매매 - 신호와 반대 종목({'KODEX200' if buy_kospi200 else '인버스'})으로 매매")
        _rest_log_event("mirror_entry", key, signal_dir=(1 if direction == "up" else -1), actual_dir=(1 if buy_kospi200 else -1), why="목표보유")

    def own_qty(sym_key: str) -> int:
        return ledger["strategies"][key][sym_key]["qty"]

    def sell_own(symbol: str, sym_key: str, suffix: str, qty: Optional[int] = None) -> bool:
        own = own_qty(sym_key)
        want = own if qty is None else min(int(qty), own)
        if want <= 0:
            return True
        want, need = _sell_guard(kis, key, sym_key, symbol, want, settle=False)
        if need <= 0:
            return True
        if want <= 0:
            return False
        res: dict = {}
        ok = sell_all(kis, symbol, f"장중-{name}-{dir_txt}시{suffix}청산", max_qty=want, tag=tag, result=res,
                      fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
        if ok and res.get("filled"):
            _ledger_record_fill(ledger, key, sym_key, "sell", res)
            sold = int(res.get("qty") or 0)
            locked = int(res.get("locked") or 0)
            if want - sold - locked > 0:
                logger.warning(f"[원장] {name} {sym_key} 원장 {want}주보다 계좌 보유가 적음 - 차이 {want - sold - locked}주 원장 정리")
                _ledger_drop(ledger, key, sym_key, want - sold - locked)
            _save_strategy_ledger(ledger)
            return want >= need and not locked
        if res.get("odno"):
            _register_pending(ledger, key, sym_key, "sell", res)
        elif res.get("ambiguous"):      # ⭐ v5.25: 접수 불명 알림이 이미 나갔다 - "주문 실패" 알림으로 덮어쓰지 않는다
            _mark_unsure_sell(key, sym_key, want)
            logger.error(f"[{name}] {symbol} 매도 접수 여부 불명 - 이번 신호 매매 중단(계좌 잔고 확인 필요)")
        else:
            logger.error(f"[{name}] {symbol} 매도 주문 실패/거부 - 이번 신호 매매 중단")
            notify_alert("error", f"{name} {symbol} 매도 주문 실패 - 이번 신호 매매 중단")
        return False

    def buy_own(symbol: str, sym_key: str, qty: int, suffix: str) -> bool:
        if _tp_entry_blocked(key, 1 if sym_key == "kospi200" else -1):      # ⭐ 2026-11-05: 익절 청산 후 같은 방향 재진입 차단
            logger.info(f"{tag} 익절 청산 후 같은 방향 재진입 차단 - {symbol} 매수 건너뜀")
            return True
        _rr = _risk_block_reason(key, 1 if sym_key == "kospi200" else -1, topup=own_qty(sym_key) > 0)      # ⭐ 2026-11-11: 위험관리(한도/합산/재진입금지) + ⭐ 2026-11-24: 매수 횟수 제한(이미 보유 중인 방향의 수량 조절은 제외)
        if _rr:
            logger.info(f"{tag} {_rr} - {symbol} 매수 건너뜀")
            return True
        qty = _clamp_buy_qty(kis, symbol, qty, name, ledger, key)
        if qty <= 0:
            return True
        res: dict = {}
        ok = buy_fixed_qty(kis, symbol, qty, f"장중-{name}-{dir_txt}시{suffix}매수", tag=tag, result=res,
                           fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
        if ok and res.get("filled"):
            _ledger_record_fill(ledger, key, sym_key, "buy", res)
            _save_strategy_ledger(ledger)
            return True
        if res.get("odno"):
            _register_pending(ledger, key, sym_key, "buy", res)
        elif res.get("ambiguous"):      # ⭐ v5.25
            logger.error(f"[{name}] {symbol} 매수 접수 여부 불명/보류 - 확인될 때까지 이 종목 신규 매수 보류")
        else:
            logger.error(f"[{name}] {symbol} 매수 주문 실패/거부")
            notify_alert("error", f"{name} {symbol} 매수 주문 실패")
        return False

    def rebalance(symbol: str, sym_key: str, target: int, suffix: str) -> bool:
        if target <= 0:
            logger.warning(f"{tag} {suffix} 목표수량 0(가격 미확인) - 수량 조정 건너뜀")
            return True
        cur = own_qty(sym_key)
        if cur == target:
            logger.info(f"[{name}] {suffix} 이미 목표 {target}주 보유 - 주문 없음")
            return True
        if cur < target:
            return buy_own(symbol, sym_key, target - cur, suffix)
        if no_trim:
            logger.info(f"[{name}] {suffix} 보유 {cur}주 > 목표 {target}주 - 종목이 바뀔 때만 매도하므로 감량 없음")
            return True
        return sell_own(symbol, sym_key, suffix, qty=cur - target)

    if buy_kospi200:
        target = _weighted_qty(get_trade_qty(KOSPI200_SYMBOL, key=key), qty_ratio)
        logger.info(f"[{name}] 순매수 {dir_txt}({prev_value}→{current_value}) [방향 {mode}] - "
                    f"자기 인버스 청산 후 KODEX200 목표 {target}주로 조정{weight_desc}")
        if sell_own(INVERSE_SYMBOL, "inverse", "인버스") and not sell_only:
            rebalance(KOSPI200_SYMBOL, "kospi200", target, "KODEX200")
    else:
        target = _weighted_qty(get_trade_qty(INVERSE_SYMBOL, key=key), qty_ratio)
        logger.info(f"[{name}] 순매수 {dir_txt}({prev_value}→{current_value}) [방향 {mode}] - "
                    f"자기 KODEX200 청산 후 인버스 목표 {target}주로 조정{weight_desc}")
        if sell_own(KOSPI200_SYMBOL, "kospi200", "KODEX200") and not sell_only:
            rebalance(INVERSE_SYMBOL, "inverse", target, "인버스")


_recon_fail_streak = 0
_recon_over_alerted = set()           # ⭐ v5.25: 계좌 > 원장 알림 중복 방지


def _ledger_reconcile(kis) -> bool:
    """원장 합계와 계좌 보유수량을 대조한다. 원장이 계좌보다 크면(어긋남) False를 돌려 신규 매매를 멈추고
    알림/경고를 남긴다(같은 불일치는 알림 1회). 계좌가 더 많은 경우(접수 불명 매수 체결/수동 매수 가능)는 최초 1회 알림.
    ⭐ v5.25: 잔고/원장 조회가 실패하면 대조 없이 진행하지 않고 False(이번 평가 보류)를 돌려준다(연속 실패 시 알림).
    잔고 조회는 첫 종목만 강제 갱신하고 두 번째는 방금 갱신한 캐시를 쓴다(API 1회)."""
    global _recon_fail_streak
    if DRY_RUN:
        return True
    ok = True
    try:
        ledger = _load_strategy_ledger(strict=True)
        first = True
        problems = []
        for sym_key, symbol in (("kospi200", KOSPI200_SYMBOL), ("inverse", INVERSE_SYMBOL)):
            led = sum(ledger["strategies"][k][sym_key]["qty"] for k in ALL_LEDGER_KEYS)
            acct = get_holding_qty(kis, symbol, force=first)
            first = False
            if led > acct:
                ok = False
                problems.append(f"{symbol} 원장 {led}주 > 계좌 {acct}주")
                sig = (ledger["date"], sym_key, led, acct)
                logger.error(f"[원장대조] {symbol} 원장 합계 {led}주 > 계좌 {acct}주 - 신규 매매 중지(15:25 청산 때 정리)")
                if sig not in _recon_alerted:
                    _recon_alerted.add(sig)
                    notify_alert("error", f"원장/계좌 불일치: {symbol} 원장 {led}주, 계좌 {acct}주 - 신규 매매 중지")
            elif led < acct:
                logger.warning(f"[원장대조] {symbol} 계좌 {acct}주 > 원장 {led}주(추적 안 되는 보유 {acct - led}주 - 미확인 체결/수동 매수 가능)")
                osig = (ledger["date"], sym_key, led, acct)
                if osig not in _recon_over_alerted:
                    _recon_over_alerted.add(osig)
                    notify_alert("warning", f"{symbol} 계좌 {acct}주 > 원장 {led}주 - 원장에 없는 보유 {acct - led}주(접수 불명 매수 체결/수동 매수 가능), 잔고·주문내역 확인 필요")
        _set_warning("recon", ("원장/계좌 불일치 - 신규 매매 중지: " + "; ".join(problems)) if problems else None)
        _recon_fail_streak = 0
    except Exception as e:
        _recon_fail_streak += 1
        ok = False
        logger.warning(f"[원장대조] 조회 실패({_recon_fail_streak}회 연속) - 대조 불가, 이번 신규 매매 보류: {e}")
        _set_warning("recon", "잔고/원장 조회 실패로 원장 대조 불가 - 신규 매매 보류")
        if _recon_fail_streak == CHECK_FAIL_ALERT_COUNT:
            notify_alert("error", f"원장 대조가 {_recon_fail_streak}회 연속 실패({str(e)[:80]}) - 조회가 복구될 때까지 신규 매매 보류")
    return ok


def _ledger_reset_to_account(kis) -> str:
    """⭐ 2026-09-23 신규: 대시보드 '원장 리셋' 버튼 처리.
    원장 합계가 계좌 보유수량보다 많아 신규 매매가 중지된 상태(_ledger_reconcile 참조)를
    수동으로 정리한다. 초과분을 원장 수량이 큰 전략부터 손익 없이 정리해(_ledger_drop)
    원장 합계를 계좌 보유수량과 같아지게 만든다. 계좌가 더 많은 경우(추적 안 되는 보유)는
    매매를 막는 상태가 아니므로 건드리지 않는다."""
    try:
        ledger, broken = _load_strategy_ledger(strict=True), False
    except Exception:
        ledger, broken = _load_strategy_ledger(), True      # 원본은 로더가 .corrupt-* 로 백업
    fixed = []
    first = True
    for sym_key, symbol in (("kospi200", KOSPI200_SYMBOL), ("inverse", INVERSE_SYMBOL)):
        led = sum(ledger["strategies"][k][sym_key]["qty"] for k in ALL_LEDGER_KEYS)
        acct = get_holding_qty(kis, symbol, force=first)
        first = False
        if led <= acct:
            continue
        excess = led - acct
        order = sorted(ALL_LEDGER_KEYS, key=lambda k: ledger["strategies"][k][sym_key]["qty"], reverse=True)
        for k in order:
            if excess <= 0:
                break
            qty = ledger["strategies"][k][sym_key]["qty"]
            if qty <= 0:
                continue
            drop = min(qty, excess)
            _ledger_drop(ledger, k, sym_key, drop)
            excess -= drop
        fixed.append(f"{symbol} 원장 {led}주→계좌 {acct}주로 정리")
    if (fixed or broken) and not _save_strategy_ledger(ledger):
        raise RuntimeError("원장 저장 실패 - 리셋하지 못했습니다(디스크/권한 확인)")
    _ledger_broken_ack()
    _unsure_sells.clear()
    _unsure_save()
    _ambig_load_once()
    with _ambig_lock:
        freed = [s for s, r in _ambig_buys.items() if r.get("found")]
        for s in freed:
            _ambig_buys.pop(s)
    if freed:
        _ambig_save()
        fixed.append(", ".join(freed) + " 늦게 확인된 매수의 차단 해제(계좌 보유분은 직접 확인)")
    if broken:
        fixed.insert(0, "손상된 원장을 빈 원장으로 다시 만듦 - 계좌 보유분은 전략이 관리하지 않으니 직접 확인")
    if fixed:
        _recon_alerted.clear()
        _set_warning("recon", None)
        msg = "; ".join(fixed)
        logger.info(f"[원장리셋] 수동 리셋 완료: {msg}")
    else:
        msg = "정리할 불일치가 없습니다(원장 ≤ 계좌)"
        logger.info(f"[원장리셋] {msg}")
    _push_strategy_summary()
    return msg


DASHBOARD_LEDGER_RESET_REQUEST_URL = DASHBOARD_BASE_URL + "/api/ledger_reset/request"
DASHBOARD_LEDGER_RESET_RESULT_URL = DASHBOARD_BASE_URL + "/api/ledger_reset/result"
_last_manual_ledger_reset_req_id = None   # 같은 요청을 두 번 처리하지 않기 위한 메모리 기록


_ledger_reset_job = {"info": None}


def _fetch_ledger_reset_request():
    """대시보드의 원장 리셋 요청을 조회. 실패/쿨다운이면 None."""
    if _dashboard_recently_failed("ledger_reset_request"):     # ⭐ v5.27: 대시보드 hang 시 2초 폴링마다 루프를 막지 않는다
        return None
    try:
        resp = requests.get(DASHBOARD_LEDGER_RESET_REQUEST_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=2)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        _mark_dashboard_failed("ledger_reset_request")
        return None  # 대시보드 미기동/일시 오류 - 쿨다운(10초) 뒤 다음 폴링에서 재시도


def _ledger_reset_poll(kis) -> None:
    """⭐ v5.31: housekeeping 스레드에서 원장 리셋 요청을 폴링해 매매 스레드가 처리할 수 있게 넘긴다."""
    if _ledger_reset_job.get("info"):
        return               # 아직 처리 안 한 요청이 있음
    info = _fetch_ledger_reset_request()
    if info and info.get("pending"):
        _ledger_reset_job["info"] = info


def handle_manual_ledger_reset_request(kis) -> None:
    """⭐ 2026-09-23 신규: 대시보드 '원장 리셋' 버튼 처리.
    대시보드가 pending 요청을 남겨두면(GET /api/ledger_reset/request) 지금 바로
    _ledger_reset_to_account()를 실행해 결과를 돌려준다(POST /api/ledger_reset/result).
    handle_manual_investor_trend_request()와 동일한 요청/결과 폴링 패턴."""
    global _last_manual_ledger_reset_req_id
    if HOUSEKEEPING_THREAD_ENABLED:
        # ⭐ v5.31: HTTP 폴링은 housekeeping 스레드(_ledger_reset_poll)가 하고, 여기서는 받아 둔 요청만 처리한다(대시보드가 느려도 매매 틱이 안 멈춤)
        info = _ledger_reset_job.pop("info", None)
        if not info:
            return
    else:
        info = _fetch_ledger_reset_request()
        if info is None:
            return
    if not info.get("pending"):
        return
    req_id = info.get("request_id")
    if req_id == _last_manual_ledger_reset_req_id:
        return  # 결과 전송이 실패해 pending이 남아 있어도 반복 처리하지 않음
    _last_manual_ledger_reset_req_id = req_id

    payload = {"request_id": req_id}
    try:
        msg = _ledger_reset_to_account(kis)
        payload.update({"ok": True, "message": msg})
    except Exception as e:
        logger.error(f"[원장리셋] 수동 리셋 실패: {e}")
        payload.update({"ok": False, "message": str(e)[:200]})
    try:
        requests.post(DASHBOARD_LEDGER_RESET_RESULT_URL, json=payload,
                      headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
    except Exception as e:
        logger.warning(f"[원장리셋] 결과 전송 실패: {e}")


def _compute_consensus_signal(signals: dict, allowed_keys=None) -> Optional[str]:
    """개인/외국인/기관 신호 중 방향이 뚜렷한(up/down) 것만 세어, 3개 중
    CONSENSUS_MIN_AGREE(기본 2)개 이상 같은 방향이면 그 방향을 다수결 신호로 돌려준다.
    엇갈리거나(예: up 1, down 1) 기준값이 부족해 방향이 아직 없는 주체가 많으면 None.
    ⭐ 2026-09-26 신규: allowed_keys가 주어지면(유사도 임계값 게이트) 그 안에 없는 주체는
    표결에서 제외한다(측정중 취급)."""
    ups = downs = 0
    for key in VOTER_KEYS:
        if allowed_keys is not None and key not in allowed_keys:
            continue
        sig = signals.get(key)
        if not sig:
            continue
        _, _, direction = sig
        if direction == "up":
            ups += 1
        elif direction == "down":
            downs += 1
    if ups >= CONSENSUS_MIN_AGREE:
        return "up"
    if downs >= CONSENSUS_MIN_AGREE:
        return "down"
    return None


_majority_state: dict = {}      # 다수결 합의가 생긴 시점의 필터2 판정

def _handle_consensus_trade(kis, signals: dict, cfg: dict, trading_on: bool, can_trade: bool,
                             pending_n: int, today_str: str, allowed_keys=None) -> None:
    """"매매 방식=다수결" 모드 처리. 개인/외국인/기관 개별 원장과 별개인 CONSENSUS_KEY
    원장으로, 3개 중 2개 이상 같은 방향일 때만 매매한다. 개별(individual) 모드의
    안전장치(자동매매 스위치/미확정주문/원장대조/전략별 손실한도)를 동일하게 적용한다.
    ⭐ 2026-09-26 신규: allowed_keys(유사도 임계값 게이트) 밖의 주체는 표결에서 제외한다."""
    name = STRATEGY_NAME[CONSENSUS_KEY]
    vote_desc = ", ".join(
        f"{STRATEGY_NAME[k]}={(signals[k][2] if signals.get(k) else '측정중')}"
        + ("" if allowed_keys is None or k in allowed_keys else "(임계값미달)")
        for k in VOTER_KEYS)
    direction = _compute_consensus_signal(signals, allowed_keys)
    if direction is None:
        _majority_state.clear()
        logger.info(f"[{name}] 방향 엇갈림/기준값 부족({vote_desc}) - 매매 없음")
        return
    if not trading_on:
        logger.info(f"[{name}] 자동매매 중지 상태 - 다수결 신호는 감지됐으나({vote_desc}) 매매 건너뜀")
        return
    if not can_trade:
        logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 매매 건너뜀")
        return
    sell_only = False
    if FILTER_CONS_IDX:
        if _majority_state.get("key") != (today_str, direction):       # 합의가 새로 생김
            now = datetime.now(KST)
            pts = _load_similarity_history(today_str).get("points") or []
            buys_up = (direction == "up") == (cfg["consensus_direction"] == TRADE_DIRECTION_FOLLOW)
            _majority_state.update(key=(today_str, direction), veto=_idx_against(
                pts, now.hour * 3600 + now.minute * 60 + now.second, 1 if buys_up else -1))
        if _majority_state.get("veto"):
            logger.info(f"[{name}] 합의 발생 시 30분 지수가 반대 - 신규 진입 금지(반대 보유분 청산만)")
            sell_only = True
    if _loss_limit_strategy() > 0:
        pnl = _strategy_pnl(_load_strategy_ledger(), CONSENSUS_KEY)
        if pnl <= -_loss_limit_strategy():
            logger.warning(f"[{name}] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_strategy():,}원 - 신규 매수 중지(청산만 허용)")
            _set_warning(f"loss:{CONSENSUS_KEY}", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sig_k = (today_str, CONSENSUS_KEY)
            if sig_k not in _loss_alerted:
                _loss_alerted.add(sig_k)
                notify_alert("warning", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sell_only = True
    if not sell_only and _total_loss_hit():                       # 전체 일일 손실한도: 신규 매수 중지(청산만 허용)
        sell_only = True
    qty_ratio, weight_desc = _qty_weight_for(cfg, signals, direction, allowed_keys=allowed_keys)   # ⭐ v5.27: 표결과 같은 게이트 기준
    logger.info(f"[{name}] 다수결 신호 {direction}({vote_desc}) [방향 {cfg['consensus_direction']}] - 매매 실행{weight_desc}")
    try:
        _run_strategy_trade(kis, CONSENSUS_KEY, direction, "다수결", vote_desc, cfg["consensus_direction"],
                            qty_ratio=qty_ratio, weight_desc=weight_desc,
                            no_trim=(cfg.get("qty_weight") == QTY_WEIGHT_AGREE),
                            sell_only=sell_only)
    except Exception as e:
        logger.error(f"[{name}] 매매 실패: {e}")
        notify_alert("error", f"{name} 전략 매매 실패: {e}")


def _compute_pair_signal(signals: dict, pair_keys, allowed_keys=None) -> Optional[str]:
    """대시보드에서 수동으로 고른 정확히 2개 주체(pair_keys)의 신호를 보고, 둘 다
    방향이 뚜렷하며(up/down) 서로 같은 방향일 때만 그 방향을 돌려준다. 둘 중 하나라도
    측정중/변동없음이거나 서로 엇갈리면 None(매매 없음).
    ⭐ 2026-09-26 신규: allowed_keys가 주어지면(유사도 임계값 게이트) 2개 중 하나라도
    그 안에 없으면 None(매매 없음)."""
    dirs = []
    for key in pair_keys:
        if allowed_keys is not None and key not in allowed_keys:
            return None
        sig = signals.get(key)
        if not sig:
            return None
        _, _, direction = sig
        if direction not in ("up", "down"):
            return None
        dirs.append(direction)
    # 2026-10-14: 선택한 주체 전부(2개 이상)가 같은 방향일 때만 신호
    if len(dirs) >= 2 and all(d == dirs[0] for d in dirs):
        return dirs[0]
    return None


def _handle_pair_trade(kis, signals: dict, cfg: dict, trading_on: bool, can_trade: bool,
                        pending_n: int, today_str: str, allowed_keys=None) -> None:
    """"매매 방식=2개 조합" 모드 처리. 대시보드에서 수동으로 고른 2개 주체(cfg["pair_keys"])
    가 서로 같은 방향일 때만, 개별 원장과 별개인 PAIR_KEY 원장으로 매매한다. 나머지 1개
    주체는 이 판단에 전혀 관여하지 않는다(측정/표시만 계속됨). 안전장치는 consensus와 동일.
    ⭐ 2026-09-26 신규: allowed_keys(유사도 임계값 게이트) 밖의 주체가 2개 중에 있으면 매매 없음."""
    name = STRATEGY_NAME[PAIR_KEY]
    pair_keys = cfg.get("pair_keys") or list(PAIR_KEYS_DEFAULT)
    label = "+".join(STRATEGY_NAME[k] for k in pair_keys)
    vote_desc = ", ".join(
        f"{STRATEGY_NAME[k]}={(signals[k][2] if signals.get(k) else '측정중')}"
        + ("" if allowed_keys is None or k in allowed_keys else "(임계값미달)")
        for k in pair_keys)
    direction = _compute_pair_signal(signals, pair_keys, allowed_keys)
    if direction is None:
        logger.info(f"[{name}({label})] 방향 엇갈림/기준값 부족({vote_desc}) - 매매 없음")
        return
    if not trading_on:
        logger.info(f"[{name}({label})] 자동매매 중지 상태 - 신호는 감지됐으나({vote_desc}) 매매 건너뜀")
        return
    if not can_trade:
        logger.warning(f"[{name}({label})] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 매매 건너뜀")
        return
    sell_only = False
    if _loss_limit_strategy() > 0:
        pnl = _strategy_pnl(_load_strategy_ledger(), PAIR_KEY)
        if pnl <= -_loss_limit_strategy():
            logger.warning(f"[{name}({label})] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_strategy():,}원 - 신규 매수 중지(청산만 허용)")
            _set_warning(f"loss:{PAIR_KEY}", f"{name}({label}) 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sig_k = (today_str, PAIR_KEY)
            if sig_k not in _loss_alerted:
                _loss_alerted.add(sig_k)
                notify_alert("warning", f"{name}({label}) 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sell_only = True
    if not sell_only and _total_loss_hit():                       # 전체 일일 손실한도: 신규 매수 중지(청산만 허용)
        sell_only = True
    qty_ratio, weight_desc = _qty_weight_for(cfg, signals, direction, _count_voters(pair_keys))
    logger.info(f"[{name}({label})] 조합 신호 {direction}({vote_desc}) [방향 {cfg['pair_direction']}] - 매매 실행{weight_desc}")
    try:
        _run_strategy_trade(kis, PAIR_KEY, direction, label, vote_desc, cfg["pair_direction"],
                            qty_ratio=qty_ratio, weight_desc=weight_desc,
                            no_trim=(cfg.get("qty_weight") == QTY_WEIGHT_AGREE),
                            sell_only=sell_only)
    except Exception as e:
        logger.error(f"[{name}({label})] 매매 실패: {e}")
        notify_alert("error", f"{name}({label}) 전략 매매 실패: {e}")


def _handle_similarity_trade(kis, signals: dict, similarity_pct: dict, cfg: dict, trading_on: bool,
                              can_trade: bool, pending_n: int, today_str: str) -> None:
    """"매매 방식=유사도 최고(자동)" 모드 처리. 개인/외국인/기관 중 이번 체크 시점에 유사도
    (지수와의 방향 일치율, 1분 고정 간격 표본으로 계산 - _latest_similarity_pct 참조)가 가장
    높은 주체 하나를 골라, 그 주체의 이번 체크 신호(up/down)로 개별 원장과 별개인
    SIMILARITY_KEY 원장으로 매매한다. 가장 높은 주체가 체크마다 바뀔 수 있다(=자동 전환) -
    다만 포지션 자체는 항상 SIMILARITY_KEY 원장 하나로 관리하므로, 전환되면 이전 주체의
    개별 몫이 아니라 이 원장의 목표 보유수량만 새 방향에 맞춰 조정된다(_run_strategy_trade의
    "목표 보유수량" 방식 - 반대 방향이면 전량매도 후 새 방향 매수, 같은 방향이면 그대로 유지).
    유사도 데이터가 아직 없거나(표본 부족) 고른 주체의 신호가 flat/측정중이면 매매하지 않는다."""
    name = STRATEGY_NAME[SIMILARITY_KEY]
    sim_desc = ", ".join(
        f"{STRATEGY_NAME[k]}=" + (f"{similarity_pct[k]:.1f}%" if similarity_pct.get(k) is not None else "데이터부족")
        for k in STRATEGY_KEYS)
    threshold = cfg.get("similarity_top_threshold", cfg.get("similarity_leader_threshold", SIMILARITY_LEADER_THRESHOLD_DEFAULT))
    top_key = _select_similarity_top_key(similarity_pct, threshold)
    if top_key is None:
        logger.info(f"[{name}] 유사도 데이터 부족 또는 임계값({threshold*100:.0f}%) 미달({sim_desc}) - 매매 없음")
        return
    top_name = STRATEGY_NAME[top_key]
    sig = signals.get(top_key)
    direction = sig[2] if sig else None
    if direction not in ("up", "down"):
        logger.info(f"[{name}] 유사도 최고 주체={top_name}({sim_desc}) - 신호 없음(flat/측정중) - 매매 없음")
        return
    if not trading_on:
        logger.info(f"[{name}] 자동매매 중지 상태 - 유사도 최고 주체={top_name} 신호는 감지됐으나({direction}) 매매 건너뜀")
        return
    if not can_trade:
        logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 매매 건너뜀")
        return
    sell_only = False
    if _loss_limit_strategy() > 0:
        pnl = _strategy_pnl(_load_strategy_ledger(), SIMILARITY_KEY)
        if pnl <= -_loss_limit_strategy():
            logger.warning(f"[{name}] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_strategy():,}원 - 신규 매수 중지(청산만 허용)")
            _set_warning(f"loss:{SIMILARITY_KEY}", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sig_k = (today_str, SIMILARITY_KEY)
            if sig_k not in _loss_alerted:
                _loss_alerted.add(sig_k)
                notify_alert("warning", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sell_only = True
    if not sell_only and _total_loss_hit():                       # 전체 일일 손실한도: 신규 매수 중지(청산만 허용)
        sell_only = True
    qty_ratio, weight_desc = _qty_weight_for(cfg, signals, direction, _count_voters((top_key,)))
    logger.info(f"[{name}] 유사도 최고 주체={top_name}({sim_desc}) 신호 {direction} "
                f"[방향 {cfg['similarity_direction']}] - 매매 실행{weight_desc}")
    try:
        _run_strategy_trade(kis, SIMILARITY_KEY, direction, top_name, sim_desc, cfg["similarity_direction"],
                            qty_ratio=qty_ratio, weight_desc=weight_desc,
                            no_trim=(cfg.get("qty_weight") == QTY_WEIGHT_AGREE),
                            sell_only=sell_only)
    except Exception as e:
        logger.error(f"[{name}] 매매 실패: {e}")
        notify_alert("error", f"{name} 전략 매매 실패: {e}")


def _idx_momentum_actionable(index_value, cfg: dict, state: dict) -> bool:
    """⭐ 2026-09-26 신규: "전략5(지수반등)"가 이번 체크에서 진입/청산 조건을 만족할지
    미리 판정한다(실제 매매는 하지 않음) - 원장대조(_ledger_reconcile)를 돌려야 하는지
    결정하는 데 쓴다. 실제 판단/실행은 _handle_idx_momentum_trade가 한다."""
    if not cfg.get("idx_momentum_enabled") or index_value is None:
        return False
    im = state.get("idx_momentum") or {}
    day_low = im.get("day_low")
    if day_low is None or index_value < day_low:
        day_low = index_value
    ledger = _load_strategy_ledger()
    holding = ledger["strategies"][IDX_MOMENTUM_KEY]["inverse"]["qty"] > 0
    if not holding:
        entry_pct = cfg.get("idx_momentum_entry_pct", IDX_MOMENTUM_ENTRY_PCT_DEFAULT)
        return day_low is not None and index_value >= day_low * (1 + entry_pct / 100.0)
    entry_high = im.get("entry_high")
    if entry_high is None or index_value > entry_high:
        entry_high = index_value
    exit_pct = cfg.get("idx_momentum_exit_pct", IDX_MOMENTUM_EXIT_PCT_DEFAULT)
    return index_value <= entry_high * (1 - exit_pct / 100.0)


def _handle_idx_momentum_trade(kis, index_value, cfg: dict, state: dict, trading_on: bool,
                                can_trade: bool, pending_n: int, today_str: str) -> None:
    """⭐ 2026-09-26 신규: "전략5(지수반등)" 처리. 개인/외국인/기관 순매수와 무관하게 코스피
    지수 가격 흐름만 보고 인버스 하나만 매매한다. cfg["idx_momentum_enabled"]로 독립적으로
    켜고 끄며, 켜져 있으면 대시보드에서 고른 매매 방식(1~4)과 무관하게 항상 병행 실행된다.
      진입: 당일 갱신 중인 지수 최저가(day_low, 보유 여부와 무관하게 매 체크 계속 갱신되고
            날짜가 바뀌면 초기화됨) 대비 +idx_momentum_entry_pct%(기본 0.15%) 이상 오르면
            인버스를 get_trade_qty(INVERSE_SYMBOL)만큼 매수.
      청산: 보유 중 진입 후 최고가(entry_high, 보유 중 계속 갱신) 대비
            -idx_momentum_exit_pct%(기본 0.40%) 이상 내려오면 전량 매도.
    개별/다수결/2개조합/유사도최고와 마찬가지로 전용 원장(IDX_MOMENTUM_KEY)을 쓰고,
    자동매매 스위치/미확정주문/원장대조/전략별 손실한도 안전장치를 동일하게 적용한다."""
    name = STRATEGY_NAME[IDX_MOMENTUM_KEY]
    if not cfg.get("idx_momentum_enabled"):
        return
    if index_value is None:
        logger.warning(f"[{name}] 지수 조회 실패 - 이번 체크는 건너뜀")
        return

    im = state.setdefault("idx_momentum", {"day_low": None, "entry_high": None})
    if im.get("day_low") is None or index_value < im["day_low"]:
        im["day_low"] = index_value
    day_low = im["day_low"]
    entry_pct = cfg.get("idx_momentum_entry_pct", IDX_MOMENTUM_ENTRY_PCT_DEFAULT)
    exit_pct = cfg.get("idx_momentum_exit_pct", IDX_MOMENTUM_EXIT_PCT_DEFAULT)

    ledger = _load_strategy_ledger()
    holding_qty = ledger["strategies"][IDX_MOMENTUM_KEY]["inverse"]["qty"]

    if holding_qty <= 0:
        im["entry_high"] = None
        entry_trigger = day_low * (1 + entry_pct / 100.0)
        if index_value < entry_trigger:
            logger.info(f"[{name}] 대기(당일저점 {day_low:.2f}, 진입선 {entry_trigger:.2f}, 현재 {index_value:.2f})")
        elif not trading_on:
            logger.info(f"[{name}] 진입조건 충족(저점 {day_low:.2f}→{index_value:.2f}, +{entry_pct:.2f}%) - "
                        f"자동매매 중지 상태, 매매 건너뜀")
        elif not can_trade:
            logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 진입 건너뜀")
        elif _tp_entry_blocked(IDX_MOMENTUM_KEY, -1):      # ⭐ 2026-11-05: 익절 청산 후 같은 방향(인버스) 재진입 차단
            logger.info(f"[{name}] 익절 청산 후 같은 방향(인버스) 재진입 차단 - 당일 진입 건너뜀")
        elif _risk_entry_blocked(IDX_MOMENTUM_KEY, -1):      # ⭐ 2026-11-11: 위험관리(한도/합산/재진입금지)
            logger.info(f"[{name}] {_risk_block_reason(IDX_MOMENTUM_KEY, -1)} - 진입 건너뜀")
        elif _total_loss_hit():
            logger.warning(f"[{name}] 전체 일일 손실한도 도달 - 신규 진입 중지")
        elif _loss_limit_strategy() > 0 and _strategy_pnl(ledger, IDX_MOMENTUM_KEY) <= -_loss_limit_strategy():
            pnl = _strategy_pnl(ledger, IDX_MOMENTUM_KEY)
            logger.warning(f"[{name}] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_strategy():,}원 - 신규 진입 중지")
            _set_warning(f"loss:{IDX_MOMENTUM_KEY}", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
            sig_k = (today_str, IDX_MOMENTUM_KEY)
            if sig_k not in _loss_alerted:
                _loss_alerted.add(sig_k)
                notify_alert("warning", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
        else:
            target = _clamp_buy_qty(kis, INVERSE_SYMBOL, get_trade_qty(INVERSE_SYMBOL, key=IDX_MOMENTUM_KEY), name, ledger, IDX_MOMENTUM_KEY)
            if target > 0:
                logger.info(f"[{name}] 저점 {day_low:.2f} 대비 +{entry_pct:.2f}% 상승({index_value:.2f}) - 인버스 {target}주 진입")
                res: dict = {}
                try:
                    ok = buy_fixed_qty(kis, INVERSE_SYMBOL, target, f"장중-{name}-반등진입", tag=f"[{name}]",
                                       result=res, fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
                except Exception as e:
                    logger.error(f"[{name}] 매수 실패: {e}")
                    notify_alert("error", f"{name} 매수 실패: {e}")
                    ok = False
                if ok and res.get("filled"):
                    _ledger_record_fill(ledger, IDX_MOMENTUM_KEY, "inverse", "buy", res)
                    _save_strategy_ledger(ledger)
                    im["entry_high"] = index_value
                elif res.get("odno"):
                    _register_pending(ledger, IDX_MOMENTUM_KEY, "inverse", "buy", res)
                    im["entry_high"] = index_value
                elif ok is not False:
                    logger.error(f"[{name}] 인버스 매수 주문 실패/거부")
                    notify_alert("error", f"{name} 인버스 매수 주문 실패")
    else:
        entry_high = im.get("entry_high")
        if entry_high is None or index_value > entry_high:
            entry_high = index_value
            im["entry_high"] = entry_high
        exit_trigger = entry_high * (1 - exit_pct / 100.0)
        if index_value > exit_trigger:
            logger.info(f"[{name}] 보유중(진입후고점 {entry_high:.2f}, 청산선 {exit_trigger:.2f}, 현재 {index_value:.2f}) - 매매 없음")
        elif not can_trade:
            logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 청산 매도 건너뜀")
        elif _sell_guard(kis, IDX_MOMENTUM_KEY, "inverse", INVERSE_SYMBOL, holding_qty, settle=False)[0] < holding_qty:
            logger.warning(f"[{name}] 계좌/원장 확인 필요 - 청산 매도 건너뜀")
        else:
            logger.info(f"[{name}] 진입후고점 {entry_high:.2f} 대비 -{exit_pct:.2f}% 하락({index_value:.2f}) - "
                        f"인버스 {holding_qty}주 청산")
            res: dict = {}
            try:
                ok = sell_all(kis, INVERSE_SYMBOL, f"장중-{name}-청산", max_qty=holding_qty, tag=f"[{name}]",
                             result=res, fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
            except Exception as e:
                logger.error(f"[{name}] 매도 실패: {e}")
                notify_alert("error", f"{name} 매도 실패: {e}")
                ok = False
            if ok and res.get("filled"):
                _ledger_record_fill(ledger, IDX_MOMENTUM_KEY, "inverse", "sell", res)
                sold = int(res.get("qty") or 0)
                locked = int(res.get("locked") or 0)
                gone = holding_qty - sold - locked
                if gone > 0:
                    logger.warning(f"[원장] {name} inverse 원장 {holding_qty}주보다 계좌 보유가 적음 - 차이 {gone}주 원장 정리")
                    _ledger_drop(ledger, IDX_MOMENTUM_KEY, "inverse", gone)
                _save_strategy_ledger(ledger)
                if not locked:          # 못 판 수량이 있으면 청산선을 유지해 다시 시도
                    im["entry_high"] = None
                    if IDX_MOMENTUM_REARM_AFTER_EXIT:
                        im["day_low"] = index_value
            elif res.get("odno"):
                _register_pending(ledger, IDX_MOMENTUM_KEY, "inverse", "sell", res)
            elif res.get("ambiguous"):
                _mark_unsure_sell(IDX_MOMENTUM_KEY, "inverse", holding_qty)
            elif ok is not False:
                logger.error(f"[{name}] 인버스 매도 주문 실패/거부")
                notify_alert("error", f"{name} 인버스 매도 주문 실패")

    _save_intraday_state(state)


def _s5u_eval(index_value, cfg: dict, s: dict, holding_dir: int, now_sec: int) -> dict:
    """S5U 판단(주문 없음). s=state["s5u"]. 반환: 갱신할 추적값 + act(None/enter/exit) + d(진입 방향) + why."""
    entry_pct = cfg.get("s5u_entry_pct", S5U_ENTRY_PCT_DEFAULT)
    exit_pct = cfg.get("s5u_exit_pct", S5U_EXIT_PCT_DEFAULT)
    stop_pct = cfg.get("s5u_stop_pct", S5U_STOP_PCT_DEFAULT)
    open_ = s.get("open") if s.get("open") is not None else index_value
    low = index_value if s.get("day_low") is None else min(s["day_low"], index_value)
    out = {"open": open_, "day_low": low, "entry_high": s.get("entry_high"), "entry_idx": s.get("entry_idx"),
           "act": None, "d": 0, "why": ""}
    if holding_dir == 0:
        out["entry_high"], out["entry_idx"] = None, None
        trigger = low * (1 + entry_pct / 100.0)
        if index_value >= trigger and now_sec <= _secs(S5U_LAST_ENTRY):
            d = -1 if index_value < open_ else 1
            tag = (f"S5(시가 {open_:.2f} 아래→인버스)" if d < 0 else f"S5R(시가 {open_:.2f} 이상→KODEX200)")
            out.update(act="enter", d=d, why=f"{tag} 저점 {low:.2f}→{index_value:.2f} +{entry_pct:.2f}%")
        return out
    eh = out["entry_high"]
    if eh is None or index_value > eh:
        eh = index_value
    out["entry_high"] = eh
    if out["entry_idx"] is None:
        out["entry_idx"] = index_value
    if holding_dir > 0 and index_value <= out["entry_idx"] * (1 - stop_pct / 100.0):
        out.update(act="exit", why=f"S5R 손절 진입지수 {out['entry_idx']:.2f}→{index_value:.2f} -{stop_pct:.2f}%")
    elif index_value <= eh * (1 - exit_pct / 100.0):
        out.update(act="exit", why=f"진입후고점 {eh:.2f}→{index_value:.2f} -{exit_pct:.2f}%")
    return out


def _s5u_actionable(index_value, cfg: dict, state: dict) -> bool:
    """이번 체크에서 S5U가 진입/청산할지 미리 판정(원장대조 필요 여부용, 상태는 바꾸지 않음)."""
    if not cfg.get("s5u_enabled") or index_value is None:
        return False
    ledger = _load_strategy_ledger()
    hd = _b8b_position_dir(ledger, S5U_KEY)
    now_sec = _secs(datetime.now(KST).strftime("%H:%M:%S"))
    return _s5u_eval(index_value, cfg, state.get("s5u") or {}, hd, now_sec)["act"] is not None


def _handle_s5u_trade(kis, index_value, cfg: dict, state: dict, trading_on: bool,
                      can_trade: bool, pending_n: int, today_str: str) -> None:
    """S5U 처리(정의는 S5U_* 상수 주석 참조). 전용 원장(S5U_KEY), 주문은 _b8b_open/_b8b_close(key=S5U_KEY) 재사용."""
    name = STRATEGY_NAME[S5U_KEY]
    if not cfg.get("s5u_enabled"):
        return
    if index_value is None:
        logger.warning(f"[{name}] 지수 조회 실패 - 이번 체크는 건너뜀")
        return
    s = state.setdefault("s5u", {"open": None, "day_low": None, "entry_high": None, "entry_idx": None})
    ledger = _load_strategy_ledger()
    hd = _b8b_position_dir(ledger, S5U_KEY)
    now_sec = _secs(datetime.now(KST).strftime("%H:%M:%S"))
    ev = _s5u_eval(index_value, cfg, s, hd, now_sec)
    for k in ("open", "day_low", "entry_high", "entry_idx"):
        s[k] = ev[k]
    try:
        if ev["act"] is None:
            logger.info(f"[{name}] {'대기' if hd == 0 else '보유중'}(시가 {ev['open']:.2f}, 저점 {ev['day_low']:.2f}, 현재 {index_value:.2f}) - 매매 없음")
        elif ev["act"] == "exit":
            if not can_trade:      # 청산은 '매매 중지' 중에도 한다
                logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 청산 건너뜀")
            else:
                logger.info(f"[{name}] {ev['why']} - {'KODEX200' if hd > 0 else '인버스'} 청산")
                if _b8b_close(kis, _mx(S5U_KEY, hd), "청산", key=S5U_KEY):
                    s["entry_high"], s["entry_idx"] = None, None
                    if S5U_REARM_AFTER_EXIT:
                        s["day_low"] = index_value
                        s["rearmed"] = True      # ⭐ v5.27(E3): 재무장 후에는 거래소 당일저가로 저점을 되돌리지 않는다
        else:  # enter
            if not trading_on:
                logger.info(f"[{name}] 진입조건 충족({ev['why']}) - 자동매매 중지 상태, 매매 건너뜀")
            elif not can_trade:
                logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 진입 건너뜀")
            elif _loss_limit_s5u() > 0 and _strategy_pnl(ledger, S5U_KEY) <= -_loss_limit_s5u():
                pnl = _strategy_pnl(ledger, S5U_KEY)
                logger.warning(f"[{name}] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_s5u():,}원 - 신규 진입 중지")
                _set_warning("loss:" + S5U_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
                if (today_str, S5U_KEY) not in _loss_alerted:
                    _loss_alerted.add((today_str, S5U_KEY))
                    notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            else:
                logger.info(f"[{name}] {ev['why']} - {'KODEX200' if ev['d'] > 0 else '인버스'} 진입")
                if _b8b_open(kis, ev["d"], "진입", key=S5U_KEY):
                    s["entry_high"], s["entry_idx"] = index_value, index_value
    except Exception as e:
        logger.error(f"[{name}] 처리 실패: {e}")
        notify_alert("error", f"{name} 처리 실패: {e}")
    _save_intraday_state(state)


# ---------------------------------------------------------------
# ⭐ 2026-10-11 신규: B8b 일중범위 돌파 + 3주체 투표 (정의는 상단 B8B_* 상수 주석 참조)
# 데이터는 1분 표본 이력(_load_similarity_history)에서 읽는다. 신호 계산(_b8b_signal)은 순수 함수라
# 이력만 주면 같은 결과가 나오므로 백테스트와 대조하기 쉽다.
# ---------------------------------------------------------------
B8B_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b8b_state.json")
_b8b_state = {"date": None, "done": {}}     # done: {"HH:MM:SS": 결과 요약} - 이미 처리한 평가 시각(재시작해도 중복 주문 방지)
_b8b_retry_after = 0.0                      # 주문이 막혔을 때(미확정/원장불일치) 재시도 최소 간격용
_b8b_alerted = set()


def _b8b_hms(sec: int) -> str:
    return f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def _b8b_slots(interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초 단위, 자정 기준) 목록: 첫 평가(기본 B8B_FIRST_EVAL)부터 interval_min(기본 B8B_INTERVAL_MIN)분마다, 마지막 평가 시각 이하까지."""
    interval_min = B8B_INTERVAL_MIN if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or B8B_FIRST_EVAL) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(B8B_LAST_EVAL), max(int(interval_min), 1) * 60
    while t <= last:
        slots.append(t)
        t += step
    return slots


def _b8b_load_state(today_str: str) -> dict:
    global _b8b_state
    if _b8b_state.get("date") == today_str:
        return _b8b_state
    st = {"date": today_str, "done": {}}
    try:
        if os.path.exists(B8B_STATE_FILE):
            with open(B8B_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[B8b] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"B8b 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[B8b] 상태 복원 실패(빈 상태로 시작): {e}")
    _b8b_state = st
    return st


def _b8b_mark_done(slot_sec: int, result: str) -> None:
    _b8b_state["done"][_b8b_hms(slot_sec)] = result
    try:
        _atomic_write_json(B8B_STATE_FILE, _b8b_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[B8b] 상태 저장 실패(무시): {e}")


def _b8b_signal(points: list, t_sec: int, edge: float = None, interval_min: int = None,
                min_votes: int = None, gap_hold_sec: int = None, open_shift_sec: int = 0) -> dict:
    """평가 시각 t_sec(자정 기준 초, 반드시 표본 시각)의 B8b 신호를 계산한다.
    반환 dict: d(+1 롱 / -1 인버스 / None 무신호), why(무신호/보류 사유), pos, hi, lo, idx, dp, df, do, votes,
    late_open(첫 유효 표본이 09:01 이후), gap(표본 공백으로 보류).
    규칙: 전일값 그대로인 시초 표본(stale_idx)은 제외 / 첫 표본 이전 시각의 누적은 첫 표본 값(=첫 점 기준 0 리베이스) /
    지수 고·저는 09:00~t 유효 표본 / 누적 값은 직전 표본 값을 이어 쓴다(forward-fill)."""
    edge = B8B_EDGE if edge is None else edge
    interval_min = B8B_INTERVAL_MIN if interval_min is None else interval_min
    min_votes = B8B_MIN_VOTES if min_votes is None else min_votes
    gap_hold_sec = B8B_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "why": "", "pos": None, "hi": None, "lo": None, "idx": None, "dp": None, "df": None,
           "do": None, "votes": None, "late_open": False, "gap": False}
    pts = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if 9 * 3600 <= ts <= t_sec:
            pts.append((ts, pt))
    pts.sort(key=lambda x: x[0])
    valid = [(ts, pt) for ts, pt in pts if pt.get("idx") is not None and not pt.get("stale_idx")]
    if not valid:
        res["why"] = "유효한 지수 표본 없음"
        return res
    if valid[-1][0] != t_sec:
        res["why"] = "평가 시각 표본에 지수 값이 없음"
        return res
    first_ts = valid[0][0]
    res["late_open"] = first_ts > _secs("09:01:00") + int(open_shift_sec)
    if gap_hold_sec and gap_hold_sec > 0:
        lb_gap = t_sec - int(interval_min) * 60      # 변화 측정 구간 시작(그 이전의 옛 공백은 무시)
        for (a, _), (b, _) in zip(valid, valid[1:]):
            if b >= lb_gap and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res
    idxs = [float(pt["idx"]) for _, pt in valid]
    hi, lo, cur = max(idxs), min(idxs), idxs[-1]
    res.update({"hi": hi, "lo": lo, "idx": cur})
    if hi <= lo:
        res["why"] = "지수 고가≤저가 - 무신호"
        return res
    pos = (cur - lo) / (hi - lo)
    res["pos"] = pos
    if pos < edge:
        d = -1
    elif pos > 1 - edge:
        d = 1
    else:
        res["why"] = f"범위 중간(pos {pos:.3f}) - 무신호"
        return res

    def val_at(field: str, t: int):
        series = [(ts, pt[field]) for ts, pt in pts if ts >= first_ts and pt.get(field) is not None]
        if not series:
            return None
        before = [v for ts, v in series if ts <= t]
        return before[-1] if before else series[0][1]

    def sign(x):
        return (x > 0) - (x < 0)

    lb = t_sec - int(interval_min) * 60
    deltas = {}
    for name, field in (("dp", "prsn"), ("df", "frgn"), ("do", "orgn")):
        v1, v0 = val_at(field, t_sec), val_at(field, lb)
        deltas[name] = None if (v1 is None or v0 is None) else v1 - v0
    res.update(deltas)
    votes = 0
    if deltas["dp"] is not None and sign(deltas["dp"]) == -d:
        votes += 1
    if deltas["df"] is not None and sign(deltas["df"]) == d:
        votes += 1
    if deltas["do"] is not None and sign(deltas["do"]) == d:
        votes += 1
    res["votes"] = votes
    if votes >= min_votes:
        res["d"] = d
        res["why"] = f"pos {pos:.3f} 방향 {'롱' if d > 0 else '인버스'} {votes}표"
    else:
        res["why"] = f"pos {pos:.3f} 방향 {'롱' if d > 0 else '인버스'}이나 {votes}표 < {min_votes}표 - 무신호"
    return res


def _safe_trade_qty_desc(d: int, key: Optional[str] = None) -> str:
    """로그용 수량 조회. 예외가 나도 write-ahead로 기록된 슬롯이 주문 없이 소실되지 않도록 문자열로 흡수한다.
    ⭐ 2026-11-01: key를 주면 그 전략의 개별 수량(없으면 일괄 수량)을 보여준다."""
    try:
        return str(get_trade_qty(KOSPI200_SYMBOL if d > 0 else INVERSE_SYMBOL, key=key))
    except Exception:
        return "?"


def _b8b_position_dir(ledger: dict, key: str = B8B_KEY) -> int:
    """전략이 보는(논리) 보유 방향. ⭐ 2026-12-06: 거울매매 중이면 실제 보유와 반대로 돌려준다(전략은 신호 방향 포지션을 든 것으로 본다)."""
    st = ledger["strategies"][key]
    if st["kospi200"]["qty"] > 0:
        d_ = 1
    elif st["inverse"]["qty"] > 0:
        d_ = -1
    else:
        return 0
    return _mx(key, d_, ledger)


def _b8b_close(kis, cur_dir: int, why: str, key: str = B8B_KEY, part_qty: Optional[int] = None) -> bool:
    """B8b가 보유한 종목을 전량 청산한다(⭐ 2026-11-14: part_qty 를 주면 그 수량만 부분 청산 - SW 09:50 전환형의 10:00 비중 축소용). 체결이 확인되면 True(미확정이면 False - 새 진입은 하지 않는다)."""
    name = STRATEGY_NAME[key]
    symbol, sym_key = (KOSPI200_SYMBOL, "kospi200") if cur_dir > 0 else (INVERSE_SYMBOL, "inverse")
    ledger = _load_strategy_ledger()
    qty = ledger["strategies"][key][sym_key]["qty"]
    if qty <= 0:
        return True
    if part_qty is not None:
        qty = min(int(qty), int(part_qty))
        if qty <= 0:
            return True
    qty, need = _sell_guard(kis, key, sym_key, symbol, qty)
    if need <= 0:
        return True                     # 미확정 매도가 정산돼 보유가 없어짐
    if qty <= 0:
        return False
    ledger = _load_strategy_ledger()    # 정산이 반영된 최신 원장
    res: dict = {}
    exc = False
    try:
        ok = sell_all(kis, symbol, f"장중-{name}-{why}", max_qty=qty, tag=f"[{name}]", result=res,
                      fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
    except Exception as e:
        logger.error(f"[{name}] {symbol} 매도 실패: {e}")
        notify_alert("error", f"{name} {symbol} 매도 실패: {e}")
        # 주문이 이미 나간 뒤의 예외일 수 있다 - res에 남은 체결/주문번호 정보로 아래에서 원장 반영/미확정 등록을 이어간다
        ok, exc = bool(res.get("filled") and int(res.get("qty") or 0) > 0), True   # sell_all/buy_fixed_qty 는 진입 직후 filled=True,qty=0 으로 초기화하므로 qty>0 확인 필수
    if ok and res.get("filled"):
        _ledger_record_fill(ledger, key, sym_key, "sell", res)
        sold = int(res.get("qty") or 0)
        locked = int(res.get("locked") or 0)
        if qty - sold - locked > 0:
            logger.warning(f"[원장] {name} {sym_key} 원장 {qty}주보다 계좌 보유가 적음 - 차이 {qty - sold - locked}주 원장 정리")
            _ledger_drop(ledger, key, sym_key, qty - sold - locked)
        _save_strategy_ledger(ledger)
        return qty >= need and not locked      # 일부만 팔았으면 청산 미완료
    if res.get("odno"):
        _register_pending(ledger, key, sym_key, "sell", res)
    elif res.get("ambiguous"):          # ⭐ v5.25
        _mark_unsure_sell(key, sym_key, qty)
        logger.error(f"[{name}] {symbol} 매도 접수 여부 불명 - 계좌 잔고 확인 필요")
    else:
        logger.error(f"[{name}] {symbol} 매도 주문 실패/거부")
        if not exc:
            notify_alert("error", f"{name} {symbol} 매도 주문 실패")
    return False


def _buy_stop_reason() -> Optional[str]:
    """신규 매수를 막아야 하면 사유, 아니면 None. 가상매매는 대상 아님. 청산 매도에는 쓰지 않는다."""
    if _virt_on():
        return None
    if not get_trading_enabled():
        return "자동매매 중지 상태"
    if _total_loss_hit():
        return "전체 일일 손실한도 도달"
    if not DRY_RUN and _ledger_broken():
        return "원장 손상 - 확인 후 '원장 리셋' 필요"
    return None


def _b8b_open(kis, d: int, why: str, key: str = B8B_KEY, qty_mult: float = 1) -> bool:
    """방향 d(+1 KODEX200 / -1 인버스)로 대시보드 "매매 고정수량"(수기 입력값, get_trade_qty)만큼 시장가 매수한다.
    ⭐ key 파라미터는 A10b 재사용용(기본값이면 B8b).
    ⭐ 2026-10-21: qty_mult(기본 1) - A7a H12강도처럼 확신 구간에서 설정수량의 N배로 진입할 때 쓴다(매수가능수량 클램프는 그대로 적용).
    ⭐ 수량은 다른 전략(개별/다수결/2개조합/유사도/지수반등)과 같은 설정값을 쓴다. 단, 매수가능수량이 부족하면
    _clamp_buy_qty가 그만큼만 사도록 줄인다(주문 거부 방지)."""
    name = STRATEGY_NAME[key]
    _d_sig = d
    d = _mx(key, d)                                 # ⭐ 2026-12-06: 거울매매면 실제 주문 방향을 뒤집는다(이후 d 는 모두 실제 방향)
    if d != _d_sig:
        logger.info(f"[{name}] 거울매매 - 신호 {'KODEX200' if _d_sig > 0 else '인버스'} → 실제 {'KODEX200' if d > 0 else '인버스'} 진입")
        _rest_log_event("mirror_entry", key, signal_dir=int(_d_sig), actual_dir=int(d), why=why)
    symbol, sym_key = (KOSPI200_SYMBOL, "kospi200") if d > 0 else (INVERSE_SYMBOL, "inverse")
    if _tp_entry_blocked(key, d):                  # ⭐ 2026-11-05: 익절 청산 후 같은 방향 재진입 차단(호출 쪽은 open_failed 로 기록)
        logger.info(f"[{name}] {symbol} 익절 청산 후 같은 방향 재진입 차단 - 진입 건너뜀")
        return False
    _rr = _risk_block_reason(key, d)                # ⭐ 2026-11-11: 위험관리(한도/합산/재진입금지)
    if _rr:
        logger.info(f"[{name}] {symbol} {_rr} - 진입 건너뜀")
        return False
    _stop = _buy_stop_reason()                     # 매매 중지·전체 손실한도: 이 함수를 쓰는 모든 전략의 신규 매수 차단(청산은 별도 경로)
    if _stop:
        logger.info(f"[{name}] {symbol} {_stop} - 진입 건너뜀")
        return False
    ledger = _load_strategy_ledger()
    qty = int(get_trade_qty(symbol, key=key))      # ⭐ 2026-11-01: 전략별 개별 수량(없으면 일괄 수량)
    if qty <= 0:
        logger.warning(f"[{name}] {symbol} 매매 고정수량이 0 이하({qty}) - 진입 건너뜀 (대시보드 '매매 고정수량' 확인)")
        notify_alert("warning", f"{name} {symbol} 매매 고정수량 {qty} - 진입 건너뜀")
        return False
    if qty_mult and abs(float(qty_mult) - 1.0) > 1e-9:
        # ⭐ 2026-10-25: X 증폭(비우호 0.5배)을 위해 소수 배수 허용. 1주 미만으로는 줄이지 않는다.
        _base_qty = qty
        qty = _scaled_qty(qty, float(qty_mult))
        if qty <= 0:
            logger.info(f"[{name}] {symbol} 고정수량 {_base_qty}주 x{float(qty_mult):g} 가 1주 미만 - 진입 건너뜀(XF_CUT_QTY_MODE=skip)")
            return False
        logger.info(f"[{name}] {symbol} 배수 x{float(qty_mult):g} 적용 - 주문수량 {qty}주(고정수량 {_base_qty}주, 방식 {XF_CUT_QTY_MODE}, 매수가능수량에 따라 줄 수 있음)")
    qty = _clamp_buy_qty(kis, symbol, qty, name, ledger, key)
    if qty <= 0:
        return False
    res: dict = {}
    exc = False
    try:
        ok = buy_fixed_qty(kis, symbol, qty, f"장중-{name}-{why}", tag=f"[{name}]", result=res,
                           fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
    except Exception as e:
        logger.error(f"[{name}] {symbol} 매수 실패: {e}")
        notify_alert("error", f"{name} {symbol} 매수 실패: {e}")
        # 주문이 이미 나간 뒤의 예외일 수 있다 - res에 남은 체결/주문번호 정보로 아래에서 원장 반영/미확정 등록을 이어간다
        ok, exc = bool(res.get("filled") and int(res.get("qty") or 0) > 0), True   # sell_all/buy_fixed_qty 는 진입 직후 filled=True,qty=0 으로 초기화하므로 qty>0 확인 필수
    if ok and res.get("filled"):
        _ledger_record_fill(ledger, key, sym_key, "buy", res)
        _save_strategy_ledger(ledger)
        return True
    if res.get("odno"):
        _register_pending(ledger, key, sym_key, "buy", res)
    elif res.get("ambiguous"):          # ⭐ v5.25: 접수 불명 알림이 이미 나갔다 - 상충하는 "주문 실패" 알림을 보내지 않는다(A10b·S4 공용)
        logger.error(f"[{name}] {symbol} 매수 접수 여부 불명/보류 - 확인될 때까지 이 종목 신규 매수 보류")
    else:
        logger.error(f"[{name}] {symbol} 매수 주문 실패/거부")
        if not exc:
            notify_alert("error", f"{name} {symbol} 매수 주문 실패")
    return False


def _b8b_tick_impl(kis) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 B8b 신호를 계산하고 매매한다.
    각 평가 시각은 하루 한 번만 처리하고(b8b_state.json에 기록 - 재시작해도 중복 주문 없음),
    평가 시각 이후 B8B_SLOT_LAG_SEC 안에 표본이 없으면 그 평가는 건너뛴다."""
    global _b8b_retry_after
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _b8b_load_state(now.date().isoformat())
    _bcfg = get_strategy_settings()      # ⭐ 2026-10-16: 간격/edge/최소표수를 대시보드 설정에서 읽는다
    b8b_interval = _bcfg.get("b8b_interval_min", B8B_INTERVAL_MIN)
    b8b_edge = _bcfg.get("b8b_edge", B8B_EDGE)
    b8b_votes = _bcfg.get("b8b_min_votes", B8B_MIN_VOTES)
    due = [s for s in _b8b_slots(b8b_interval, _cfg_first_eval(_bcfg, "b8b", B8B_FIRST_EVAL)) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():      # ⭐ 2026-10-17: 거래정지 의심 중에는 평가·주문 보류(재개 후 처리)
        return
    if time.time() < _b8b_retry_after:
        return
    name = STRATEGY_NAME[B8B_KEY]
    today_str = now.date().isoformat()
    # 가장 이른 미처리 평가부터. 평가 시각을 한참 지난 것(재시작 등)은 건너뛴다.
    slot = due[0]
    if _halt_late_sec(slot, now_sec) > B8B_SLOT_LAG_SEC + 60:
        logger.warning(f"[{name}] {_b8b_hms(slot)} 평가 시각을 {_halt_late_sec(slot, now_sec)}초 넘겨 건너뜀")
        _b8b_mark_done(slot, "missed")
        return

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > B8B_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > B8B_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _b8b_mark_done(slot, "no_sample")
        return      # 아직 표본이 안 쌓였으면 다음 틱에 다시

    # 평가 표본의 ETF 가격으로 평가손익용 최근 가격을 갱신(손실한도 판정 정확도)
    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    sig = _b8b_signal(points, eval_ts, edge=b8b_edge, interval_min=b8b_interval, min_votes=b8b_votes,
                      open_shift_sec=_open_shift_sec(today_str))
    tag = f"[{name}] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if sig["late_open"] and today_str not in _b8b_alerted:
        _b8b_alerted.add(today_str)
        logger.warning(f"[{name}] 오늘 첫 유효 표본이 09:01 이후(시초 누락) - 누적은 첫 점 기준으로 리베이스, 신호 신뢰도 낮음")
        notify_alert("warning", f"{name}: 시초 표본 누락일(첫 점 09:01 이후) - 신호 신뢰도 낮음")
    if sig["late_open"] and B8B_HOLD_ON_LATE_OPEN:
        logger.info(f"{tag} 시초 누락일 - 신호 보류")
        _b8b_mark_done(slot, "late_open_hold")
        return
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning("b8b_gap", f"{name}: {sig['why']}")
        _b8b_mark_done(slot, "gap_hold")
        return
    if sig["d"] is not None:
        logger.info(f"{tag} 신호 {sig['why']} (Δ개인 {_fmt_amt(sig['dp'])}, Δ외인 {_fmt_amt(sig['df'])}, Δ기관 {_fmt_amt(sig['do'])})")
    else:
        logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    d = sig["d"]
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger)
    if d is None or d == cur_dir:
        if d is not None:
            logger.info(f"{tag} 같은 방향 신호 - 포지션 유지")
        _b8b_mark_done(slot, f"hold:{d}")
        return

    # 여기부터는 주문이 필요한 경우(신규 진입 또는 반대 전환)
    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _b8b_mark_done(slot, f"trading_off:{d}")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _b8b_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > B8B_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _b8b_mark_done(slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션/손익을 다시 판정한다
    # (정산에서 방금 체결 확정된 수량을 모르고 같은 방향으로 한 번 더 진입하는 것을 막는다).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, B8B_KEY)
    if d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _b8b_mark_done(slot, f"hold:{d}")
        return

    allow_entry = True
    if _loss_limit_b8b() > 0:
        pnl = _strategy_pnl(ledger, B8B_KEY)
        if pnl <= -_loss_limit_b8b():
            allow_entry = False
            logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_b8b():,}원 - 신규 진입 중지(청산만 허용)")
            _set_warning("loss:" + B8B_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            if (today_str, B8B_KEY) not in _loss_alerted:
                _loss_alerted.add((today_str, B8B_KEY))
                notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")

    # ⭐ write-ahead: 주문을 내기 "전에" 이 슬롯을 처리중으로 기록한다. 체결 대기 중 프로세스가 죽어 재시작되면
    # 같은 슬롯을 다시 처리해 중복 진입하는 것을 막는다(원장 대조는 계좌>원장을 못 잡는다).
    _b8b_mark_done(slot, "in_progress")
    result = f"trade:{d}"
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산")
        if not _b8b_close(kis, _mx(B8B_KEY, cur_dir), "반대신호청산"):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _b8b_mark_done(slot, "close_unconfirmed")
            _push_strategy_summary()
            return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, B8B_KEY)}주 진입")
        if not _b8b_open(kis, d, "진입"):
            result = "open_failed"
    else:
        result = "entry_blocked_loss_limit"
    _b8b_mark_done(slot, result)
    _push_strategy_summary()


def _b8b_tick(kis) -> None:
    """B8b 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("b8b_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), B8B_KEY):
        return
    with _virtual_ctx(virt):
        _b8b_tick_impl(kis)


_b8b_err_ts = 0.0


def _b8b_tick_guarded(kis) -> None:
    """B8b 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    global _b8b_err_ts
    if time.time() - _b8b_err_ts < 30:
        return
    try:
        _b8b_tick(kis)
    except Exception as e:
        _b8b_err_ts = time.time()
        logger.error(f"[B8b] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"B8b 처리 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-11-05 신규: 익절 모니터 (설정/규칙은 위 "익절(Take-Profit) 설정" 주석 참조).
# 매매 루프(trade_steps) 맨 앞에서 매 틱 호출되고, 내부에서 TAKE_PROFIT_CHECK_SEC 간격으로만 동작한다.
# 같은 스레드에서 순차 실행되므로 다른 전략의 주문과 겹치지 않는다. 청산은 _b8b_close(원장 기준 전량, 체결 확인) 재사용.
# ---------------------------------------------------------------
_tp_state = {"date": None, "blocked": {}}      # blocked: {전략키: [방향(+1/-1), ...]} - 당일 재진입 차단 목록
_tp_next_ts = 0.0
_tp_state_v = {"date": None, "blocked": {}}
_tp_next_ts_v = 0.0
_tp_err_ts = 0.0


def _tp_load_state(today_str: str) -> dict:
    global _tp_state, _tp_state_v
    virt = _virt_on()
    cur = _tp_state_v if virt else _tp_state
    path = _virt_file(TAKE_PROFIT_STATE_FILE) if virt else TAKE_PROFIT_STATE_FILE
    if cur.get("date") == today_str:
        return cur
    st = {"date": today_str, "blocked": {}}
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("blocked"), dict):
                for k, dirs in raw["blocked"].items():
                    if k in ALL_LEDGER_KEYS and isinstance(dirs, list):
                        st["blocked"][k] = [d for d in dirs if d in (1, -1)]
    except Exception as e:
        logger.warning(f"[익절] 상태 파일 읽기 실패(오늘 차단 목록 없이 시작): {e}")
    if virt:
        _tp_state_v = st
    else:
        _tp_state = st
    return st


def _tp_save_state() -> None:
    try:
        path, state = (_virt_file(TAKE_PROFIT_STATE_FILE), _tp_state_v) if _virt_on() else (TAKE_PROFIT_STATE_FILE, _tp_state)
        _atomic_write_text(path, json.dumps(state, ensure_ascii=False))
    except Exception as e:
        logger.warning(f"[익절] 상태 파일 저장 실패(메모리 차단 목록은 유지): {e}")


def _tp_entry_blocked(key: str, d: int) -> bool:
    """익절로 청산한 (전략, 방향)의 당일 재진입 차단 여부. d: +1 KODEX200 / -1 인버스. 가상매매는 대상 아님."""
    if not TAKE_PROFIT_BLOCK_SAME_DIR:
        return False
    st = _tp_load_state(datetime.now(KST).date().isoformat())
    return d in (st["blocked"].get(key) or [])


def _tp_pct_for(key: str, cfg: Optional[dict] = None) -> float:
    """전략의 유효 익절 %: 개별값(있으면, 0 포함) → 전체값 순. 가상매매는 0."""
    if key == "xadd":      # ⭐ 2026-12-05: 추가전략은 자체 규칙(+2% 이동/종가 청산)만 쓰므로 일괄 익절 제외
        return 0.0
    try:
        tp = (cfg if cfg is not None else _get_strategy_settings_raw()).get("take_profit") or {}
    except Exception:
        return 0.0
    per = tp.get("per_strategy") or {}
    if key in per:
        return float(per[key])
    return float(tp.get("global_pct") or 0.0)


def _take_profit_tick_impl(kis) -> None:
    global _tp_next_ts, _tp_next_ts_v
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    hhmm = now.strftime("%H:%M")
    if hhmm < "09:01" or hhmm >= INTRADAY_FINAL_SELL_TIME:      # 15:25부터는 전량청산이 처리한다
        return
    if time.time() < (_tp_next_ts_v if _virt_on() else _tp_next_ts):
        return
    if _virt_on():
        _tp_next_ts_v = time.time() + TAKE_PROFIT_CHECK_SEC
    else:
        _tp_next_ts = time.time() + TAKE_PROFIT_CHECK_SEC
    cfg = _get_strategy_settings_raw()
    tp = cfg.get("take_profit") or {}
    if not (float(tp.get("global_pct") or 0) > 0 or any(float(v) > 0 for v in (tp.get("per_strategy") or {}).values())):
        return                                                  # 익절 설정이 전혀 없으면 원장도 읽지 않는다
    if _market_halted():          # 익절은 '매매 중지' 중에도 동작한다(청산 전용)
        return
    ledger = _load_strategy_ledger()
    targets = []                                                # (전략키, 방향, sym_key, 익절%)
    for key in ALL_LEDGER_KEYS:
        st = ledger["strategies"].get(key)
        pct = _tp_pct_for(key, cfg) if st else 0.0
        if pct <= 0:
            continue
        for sk, d in (("kospi200", 1), ("inverse", -1)):
            if st[sk]["qty"] > 0 and st[sk]["cost"] > 0:
                targets.append((key, d, sk, pct))
    if not targets:
        return
    pending_keys = {p.get("key") for p in (ledger.get("pending") or [])}
    if any(t[0] in pending_keys for t in targets):              # 미확정 주문이 있으면 먼저 정산(남아 있으면 그 전략은 건너뜀)
        _settle_pending_orders(kis)
        ledger = _load_strategy_ledger()
        pending_keys = {p.get("key") for p in (ledger.get("pending") or [])}
    for sk in {t[2] for t in targets}:                          # 보유 종목 현재가만 조회
        symbol = KOSPI200_SYMBOL if sk == "kospi200" else INVERSE_SYMBOL
        try:
            out = (_get_price_quick(kis, symbol).get("output", {}) or {})
            px = float(out.get("stck_prpr", 0)) or None
        except Exception as e:
            logger.debug(f"[익절] {symbol} 현재가 조회 실패(이번 점검 건너뜀): {e}")
            px = None
        if px:
            _last_prices[sk] = px
    today_str = now.date().isoformat()
    for key, d, sk, pct in targets:
        if key in pending_keys:
            continue
        px = _last_prices.get(sk)
        pos = ledger["strategies"][key][sk]
        if not px or pos["qty"] <= 0 or pos["cost"] <= 0:
            continue
        ret = _position_unrealized(pos, px) / pos["cost"] * 100.0
        if ret < pct:
            continue
        name = STRATEGY_NAME.get(key, key)
        side_txt = "KODEX200" if d > 0 else "인버스"
        logger.info(f"[{name}] 익절 조건 충족: {side_txt} 평가수익률 {ret:+.2f}% ≥ +{pct:g}% - 전량 청산")
        st = _tp_load_state(today_str)          # 주문 전에 기록: 체결 확인이 늦어도 재진입 차단
        if d not in st["blocked"].setdefault(key, []):
            st["blocked"][key].append(d)
            _tp_save_state()
        if _b8b_close(kis, d, f"익절+{pct:g}%", key=key):
            if not _virt_on():
                notify_alert("info", f"{name} {side_txt} 익절 청산(평가수익률 {ret:+.2f}% ≥ +{pct:g}%)"
                                 + (" - 오늘 같은 방향 재진입 차단" if TAKE_PROFIT_BLOCK_SAME_DIR else ""))
            ledger = _load_strategy_ledger()                    # 청산 반영 후 다음 대상 계산
            try:
                _push_strategy_summary()
            except Exception as e:
                logger.debug(f"[익절] 전략 요약 갱신 실패(무시): {e}")
        else:
            logger.warning(f"[{name}] 익절 청산 체결 미확인 - 다음 점검에서 다시 판정")
            ledger = _load_strategy_ledger()


_virtual_err_ts = {}


def _virtual_tick_guarded(impl, tag: str, kis) -> None:
    """가상 원장 점검. 실패하면 실매매처럼 30초 쉰다(경고가 매 틱 쌓이지 않게)."""
    if time.time() - _virtual_err_ts.get(tag, 0) < 30:
        return
    try:
        with _virtual_ctx(True):
            impl(kis)
    except Exception as e:
        _virtual_err_ts[tag] = time.time()
        logger.warning(f"[{tag}] 가상매매 처리 실패(실매매에는 영향 없음): {e}")


def _take_profit_tick_guarded(kis) -> None:
    """익절 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 반복되지 않게 30초 쉰다."""
    global _tp_err_ts
    if time.time() - _tp_err_ts < 30:
        return
    try:
        _take_profit_tick_impl(kis)
    except Exception as e:
        _tp_err_ts = time.time()
        logger.error(f"[익절] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"익절 처리 실패: {e}")
    _virtual_tick_guarded(_take_profit_tick_impl, "익절", kis)


# ---------------------------------------------------------------
# ⭐ 2026-11-11 신규: 위험관리 엔진 (설정/규칙은 위 "위험관리(Risk Guard) 설정" 주석 참조).
#   - _risk_guard_tick_guarded : 매 틱 호출, RISK_CHECK_SEC 간격으로 ①전략별 한도 ③합산한도를 점검해 청산 + 당일 중지.
#   - _risk_block_reason       : 신규 진입 직전 점검(한도 중지 / 합산 중지 / 재진입금지 중이면 사유 문자열).
#   - _risk_note_loss_exit     : 손실 청산이 원장에 반영될 때(_ledger_sell) 호출 - 같은 방향 재진입금지 시각을 기록한다.
#   상태(오늘 중지된 전략/합산 중지/재진입금지 만료 시각)는 risk_guard_state.json 에 저장돼 재시작해도 이어진다.
# ---------------------------------------------------------------
# ---------------------------------------------------------------
# ⭐ 2026-12-05 신규: 검증 옵션 - 대시보드 "검증 옵션"(설정 verify_opts)에서 켜고 끈다. 설정이 없거나 손상이면 전부 OFF. 변경은 최대 30초 안에 반영.
#   verify_opts = {"streak_pf": {"enabled": false, "keys": ["sw4c","sw3c","sw2c"]},   # 규칙 A: keys 전략의 연속손실 종료를 그날 누적 실현손익이 + 인 동안 유예(상한 없음)
#                  "xadd": {"mode": "off", "scale": 0.5}}                               # 추가전략: off / virtual(가상 원장, 크기 1배) / live(실주문, 고정수량 x scale, 권고 1/3~1/2)
#   비상용 환경변수 STREAK_PF=0|1, XADD_MODE=off|virtual|live, XADD_SCALE 이 대시보드 값보다 우선한다.
#   규칙 A 의 기본 대상은 12·15·21번(sw4c·sw3c·sw2c)이며 7번(pcf)·개인반대 계열은 현행 그대로(대시보드에서 따로 고르지 않는 한).
# ---------------------------------------------------------------
VERIFY_XADD_MODES = ("off", "virtual", "live")
STREAK_PF_KEYS = ("sw4c", "sw3c", "sw2c")


XADD_DEFAULT = {"mode": "off", "scale": 0.5, "trigger_pct": 2.0, "shift_pct": 30.0, "start": "10:00", "close": "15:19", "standalone": True, "keys": []}


def _xadd_valid_hhmm(v, lo: str, hi: str):
    """\"HH:MM\" 문자열이고 lo~hi 범위면 그대로, 아니면 None."""
    try:
        if not isinstance(v, str) or len(v) != 5 or v[2] != ":":
            return None
        h, m = int(v[:2]), int(v[3:])
        t = h * 60 + m
        a = int(lo[:2]) * 60 + int(lo[3:])
        b = int(hi[:2]) * 60 + int(hi[3:])
        return v if (0 <= m < 60 and a <= t <= b) else None
    except Exception:
        return None


def _xadd_fields(xa, known_keys) -> dict:
    """xadd dict 에서 유효한 필드만 뽑는다(없거나 잘못된 필드는 빠짐)."""
    one = {}
    if not isinstance(xa, dict):
        return one
    if xa.get("mode") in ("off", "virtual", "live"):
        one["mode"] = xa["mode"]
    def _num(k, lo, hi):
        v = xa.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= float(v) <= hi:
            one[k] = float(v)
    _num("scale", 0.0001, 1.0)
    _num("trigger_pct", 0.1, 20.0)
    _num("shift_pct", 5.0, 100.0)
    s_ = _xadd_valid_hhmm(xa.get("start"), "09:05", "14:00")
    c_ = _xadd_valid_hhmm(xa.get("close"), "14:00", "15:19")
    if s_:
        one["start"] = s_
    if c_:
        one["close"] = c_
    if isinstance(xa.get("standalone"), bool):
        one["standalone"] = xa["standalone"]
    if isinstance(xa.get("keys"), list):
        want = set(k for k in xa["keys"] if isinstance(k, str))
        one["keys"] = [k for k in known_keys if k in want and k != "xadd"]
    return one


def _xadd_merge(out_xa: dict) -> dict:
    """시작/청산 시각 일관성(청산이 시작보다 10분 이상 뒤)이 깨지면 시각만 기본값으로."""
    try:
        sh, sm = (int(x) for x in out_xa["start"].split(":"))
        ch, cm = (int(x) for x in out_xa["close"].split(":"))
        if ch * 60 + cm - (sh * 60 + sm) < 10:
            out_xa["start"], out_xa["close"] = XADD_DEFAULT["start"], XADD_DEFAULT["close"]
    except Exception:
        out_xa["start"], out_xa["close"] = XADD_DEFAULT["start"], XADD_DEFAULT["close"]
    return out_xa

def _verify_opts_default() -> dict:
    return {"streak_pf": {"enabled": False, "keys": list(STREAK_PF_KEYS)}, "xadd": {**XADD_DEFAULT, "keys": []}}


def _sanitize_verify_opts(raw) -> dict:
    """알 수 없는/범위 밖 값은 버리고 항상 유효한 verify_opts 를 돌려준다(대시보드 서버의 같은 이름 함수와 규칙 동일)."""
    out = _verify_opts_default()
    if not isinstance(raw, dict):
        return out
    sp = raw.get("streak_pf")
    if isinstance(sp, dict):
        if isinstance(sp.get("enabled"), bool):
            out["streak_pf"]["enabled"] = sp["enabled"]
        if isinstance(sp.get("keys"), list):
            want = set(k for k in sp["keys"] if isinstance(k, str))
            out["streak_pf"]["keys"] = [k for k in ALL_LEDGER_KEYS if k in want and k != "xadd"]
    out["xadd"].update(_xadd_fields(raw.get("xadd"), [k for k in ALL_LEDGER_KEYS]))
    _xadd_merge(out["xadd"])
    return out


_verify_opts_cache = {"ts": 0.0, "val": None}


def _verify_options() -> dict:
    now = time.time()
    c = _verify_opts_cache
    if c["val"] is not None and now - c["ts"] < 5:
        return c["val"]
    try:
        v = _strategy_settings_cache.get("value")
        if v is None:
            v = _get_strategy_settings_raw()
        out = _sanitize_verify_opts((v or {}).get("verify_opts"))
    except Exception:
        out = _verify_opts_default()
    _e = os.environ.get("STREAK_PF")
    if _e is not None:
        out["streak_pf"]["enabled"] = _e.strip().lower() in ("1", "true", "on", "yes")
    _e = (os.environ.get("XADD_MODE") or "").strip().lower()
    if _e in VERIFY_XADD_MODES:
        out["xadd"]["mode"] = _e
    try:
        _e = os.environ.get("XADD_SCALE")
        if _e and 0 < float(_e) <= 1:
            out["xadd"]["scale"] = float(_e)
    except ValueError:
        pass
    c["ts"], c["val"] = now, out
    return out


def _streak_pf_exempt(key: str, pnl_day: float) -> bool:
    """규칙 A: 대시보드에서 고른 전략(기본 12·15·21번)은 그날 누적 실현손익이 + 이면 연속손실 종료를 유예한다(옵션이 켜져 있을 때만)."""
    sp = _verify_options().get("streak_pf") or {}
    return bool(sp.get("enabled")) and key in (sp.get("keys") or ()) and float(pnl_day) > 0


# ---------------------------------------------------------------
# ⭐ 2026-12-06 신규: 전일 급등 다음날 쉬기 / 거울매매 (대시보드 설정 rest_rule, 기본 꺼짐. 변경은 최대 30초 안에 반영)
#   rest_rule = {"enabled": false, "threshold_pct": 1.5, "default_mode": "rest", "apply_virtual": true, "per_strategy": {전략키: "rest"|"mirror"|"off"}}
#   ■ 발동 조건: 직전 거래일 지수 등락률(일별통계와 같은 정의 = 첫 유효 지수 표본→마지막 표본, _calc_day_market_pct) >= +threshold_pct.
#   ■ 쉬기(rest)  : 그날 그 전략은 신규 매수를 하지 않는다(_risk_block_reason 에서 차단 - 모든 진입 경로가 거치는 관문).
#   ■ 거울(mirror): 전략은 평소처럼 신호·청산을 판단하되(논리 방향), 실제 주문은 반대 종목으로 낸다(KODEX200 ↔ 인버스).
#       - 진입: _b8b_open / _run_strategy_trade 에서 방향을 뒤집는다. 보유 방향 판정(_b8b_position_dir)도 뒤집어 읽으므로
#         전략은 자기가 "신호 방향 포지션"을 들고 있는 것으로 보고, 청산·갈아타기 시각도 원래 전략과 같다.
#       - 익절/위험관리/일 손실한도는 실제 포지션 기준으로 그대로 적용된다(거울에도 유효).
#       - 전략 안에서 "당일 실현손익" 등 실제 손익을 보고 판단하는 규칙(예: 손실 후 표 수 강화)은 거울에서는 실제(반대) 손익을 본다.
#       - idx_momentum(인버스 전용 반등진입)은 거울이 의미 없어 쉬기로 처리하고, xadd(양쪽 동시 보유)는 적용 대상이 아니다.
#   ■ 그날 첫 판정(전일 등락 확인) 때 전략별 동작을 확정해 그날 끝까지 유지한다(rest_rule_state.json, 재시작해도 이어짐).
#     이미 그날 거래한 전략은 규칙이 중간에 켜져도 그날은 적용하지 않는다(포지션 방향이 뒤집히는 것 방지).
#   ■ 기록: rest_rule_log.jsonl 에 쉬기로 건너뛴 신호 / 거울로 뒤집은 진입을 남긴다(20거래일 뒤 "적용 vs 미적용" 비교용).
#   비상용 환경변수 REST_RULE=0|1 이 대시보드 값보다 우선한다. 전일 자료가 없으면 규칙은 작동하지 않는다(경고 표시, 매 분 재시도).
# ---------------------------------------------------------------
REST_RULE_MODES = ("rest", "mirror", "off")
REST_RULE_EXEMPT_KEYS = ("xadd",)
REST_RULE_DEFAULT = {"enabled": False, "threshold_pct": 1.5, "default_mode": "rest", "apply_virtual": True}
REST_RULE_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rest_rule_state.json")
REST_RULE_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rest_rule_log.jsonl")
REST_RULE_MAX_ABS_PCT = 30.0          # 전일 등락 절댓값이 이보다 크면 자료 이상으로 보고 쓰지 않는다


def _rest_rule_default() -> dict:
    return {**REST_RULE_DEFAULT, "per_strategy": {}}


def _sanitize_rest_rule(raw) -> dict:
    """알 수 없는/범위 밖 값은 버리고 항상 유효한 rest_rule 을 돌려준다(대시보드 서버의 같은 이름 함수와 규칙 동일)."""
    out = _rest_rule_default()
    if not isinstance(raw, dict):
        return out
    if isinstance(raw.get("enabled"), bool):
        out["enabled"] = raw["enabled"]
    v = raw.get("threshold_pct")
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0.1 <= float(v) <= 10.0:
        out["threshold_pct"] = float(v)
    if raw.get("default_mode") in REST_RULE_MODES:
        out["default_mode"] = raw["default_mode"]
    if isinstance(raw.get("apply_virtual"), bool):
        out["apply_virtual"] = raw["apply_virtual"]
    ps = raw.get("per_strategy")
    if isinstance(ps, dict):
        out["per_strategy"] = {k: ps[k] for k in ALL_LEDGER_KEYS if k not in REST_RULE_EXEMPT_KEYS and ps.get(k) in REST_RULE_MODES}
    return out


_rest_cfg_cache = {"ts": 0.0, "val": None}


def _rest_rule_cfg() -> dict:
    """쉬기/거울 설정(검증된 값). 설정 캐시만 읽는다(5초 캐시). 없거나 손상이면 꺼짐."""
    now = time.time()
    c = _rest_cfg_cache
    if c["val"] is not None and now - c["ts"] < 5:
        return c["val"]
    try:
        v = _strategy_settings_cache.get("value")
        if v is None:
            v = _get_strategy_settings_raw()
        out = _sanitize_rest_rule((v or {}).get("rest_rule"))
    except Exception:
        out = _rest_rule_default()
    _e = os.environ.get("REST_RULE")
    if _e is not None:
        out["enabled"] = _e.strip().lower() in ("1", "true", "on", "yes")
    c["ts"], c["val"] = now, out
    return out


_rest_state = {"date": None, "prev_date": None, "prev_pct": None, "frozen": {}}
_rest_next_try = 0.0
_rest_seen = set()                 # 이미 기록한 (이벤트, 전략, 방향) - 로그 중복 방지(저장 안 함)
_rest_lock = threading.RLock()


def _rest_save_state() -> None:
    try:
        with _rest_lock:
            data = {k: _rest_state.get(k) for k in ("date", "prev_date", "prev_pct", "frozen")}
        _atomic_write_json(REST_RULE_STATE_FILE, data, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[쉬기/거울] 상태 저장 실패(무시): {e}")


def _rest_load_state(today_str: str) -> dict:
    global _rest_state, _rest_next_try
    with _rest_lock:
        if _rest_state.get("date") == today_str:
            return _rest_state
        _set_warning("rest_rule", None)                  # 새 날: 전날 표시 해제
        _set_warning("rest_rule_data", None)
        _rest_seen.clear()
        _rest_next_try = 0.0
        st = {"date": today_str, "prev_date": None, "prev_pct": None, "frozen": {}}
        try:
            if os.path.exists(REST_RULE_STATE_FILE):
                with open(REST_RULE_STATE_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict) and raw.get("date") == today_str:
                    pp = raw.get("prev_pct")
                    if isinstance(pp, (int, float)) and not isinstance(pp, bool) and math.isfinite(pp):
                        st["prev_pct"] = float(pp)
                        st["prev_date"] = raw.get("prev_date") if isinstance(raw.get("prev_date"), str) else None
                    if isinstance(raw.get("frozen"), dict):
                        st["frozen"] = {k: v for k, v in raw["frozen"].items() if k in ALL_LEDGER_KEYS and v in ("none", "rest", "mirror")}
        except Exception as e:
            logger.warning(f"[쉬기/거울] 상태 파일 읽기 실패(오늘 판정부터 다시 시작): {e}")
        _rest_state = st
        return st


def _rest_prev_trading_date(today: date) -> Optional[str]:
    d = today - timedelta(days=1)
    for _ in range(15):
        try:
            if is_trading_day(d):
                return d.isoformat()
        except Exception:
            return None
        d -= timedelta(days=1)
    return None


def _rest_prev_info(today_str: str) -> dict:
    """직전 거래일 지수 등락률을 구해 오늘 상태에 담는다. 실패하면 60초 뒤 다시 시도(그동안은 prev_pct=None)."""
    global _rest_next_try
    st = _rest_load_state(today_str)
    if st.get("prev_pct") is not None:
        return st
    now_ts = time.time()
    if now_ts < _rest_next_try:
        return st
    _rest_next_try = now_ts + 60
    try:
        prev = _rest_prev_trading_date(date.fromisoformat(today_str))
        pct = _calc_day_market_pct(prev) if prev else None
        if pct is not None and not (math.isfinite(pct) and abs(pct) <= REST_RULE_MAX_ABS_PCT):
            logger.warning(f"[쉬기/거울] {prev} 지수 등락 {pct}% 비정상 - 사용하지 않음(이력 확인 필요)")
            pct = None
        if pct is None:
            _set_warning("rest_rule_data", f"쉬기/거울 규칙: 직전 거래일({prev or '?'}) 지수 등락 자료가 없어 오늘 규칙이 작동하지 않습니다(60초마다 재시도)")
            logger.warning(f"[쉬기/거울] 직전 거래일({prev}) 지수 등락 계산 불가 - 규칙 미작동(재시도 대기)")
        else:
            with _rest_lock:
                st["prev_date"], st["prev_pct"] = prev, float(pct)
            _set_warning("rest_rule_data", None)
            logger.info(f"[쉬기/거울] 직전 거래일 {prev} 지수 등락 {pct:+.2f}% (기준 +{_rest_rule_cfg()['threshold_pct']:g}%)")
            _rest_save_state()
    except Exception as e:
        logger.warning(f"[쉬기/거울] 직전 거래일 등락 계산 실패(규칙 미작동, 재시도): {e}")
    return st


def _rest_log_event(event: str, key: str, **kw) -> None:
    """rest_rule_log.jsonl 에 한 줄 추가(실패해도 매매에는 영향 없음)."""
    try:
        rec = {"ts": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"), "event": event, "key": key, "virtual": bool(_virt_on()),
               "prev_date": _rest_state.get("prev_date"), "prev_pct": _rest_state.get("prev_pct"), **kw}
        with open(REST_RULE_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _rest_has_activity(key: str, ledger: Optional[dict] = None) -> bool:
    """오늘 이 전략이 이미 거래했거나 보유 중이면 True(중간에 규칙이 켜져도 포지션 방향이 뒤집히지 않게)."""
    try:
        if ledger is None:
            ledger = _load_strategy_ledger()
        s_ = ledger["strategies"][key]
        return bool(s_["kospi200"]["qty"] > 0 or s_["inverse"]["qty"] > 0 or int(s_.get("trades") or 0) > 0)
    except Exception:
        return True            # 확인 못 하면 안전하게 "활동 있음"(오늘은 적용하지 않음)


def _rest_summary_warning() -> None:
    fz = _rest_state.get("frozen") or {}
    rn, mn = sum(1 for v in fz.values() if v == "rest"), sum(1 for v in fz.values() if v == "mirror")
    pct = _rest_state.get("prev_pct")
    if rn + mn > 0 and pct is not None:
        _set_warning("rest_rule", f"전일({_rest_state.get('prev_date')}) 지수 {pct:+.2f}% - 오늘 쉬기 {rn}개 · 거울매매 {mn}개 전략(판정된 전략 기준)")


def _rest_mode_for(key: str, ledger: Optional[dict] = None) -> str:
    """오늘 이 전략의 동작: "none"(평소대로) / "rest"(신규 매수 안 함) / "mirror"(반대 종목으로 매매).
    그날 첫 판정에서 확정해 끝까지 유지한다. 계산 실패/자료 없음이면 "none"(막지 않음)."""
    try:
        if key in REST_RULE_EXEMPT_KEYS:
            return "none"
        today_str = datetime.now(KST).date().isoformat()
        st = _rest_load_state(today_str)
        fz = st["frozen"].get(key)
        if fz is not None:
            return fz
        cfg = _rest_rule_cfg()
        if not cfg["enabled"]:
            return "none"
        if _virt_on() and not cfg["apply_virtual"]:
            return "none"
        want = cfg["per_strategy"].get(key, cfg["default_mode"])
        if want not in ("rest", "mirror"):
            return "none"
        pct = _rest_prev_info(today_str).get("prev_pct")
        if pct is None:
            return "none"
        res = want if pct >= float(cfg["threshold_pct"]) else "none"
        if key == IDX_MOMENTUM_KEY and res == "mirror":
            res = "rest"                      # 인버스 전용 반등진입은 거울이 의미 없음 → 쉬기
        if res != "none" and _rest_has_activity(key, ledger):
            logger.info(f"[쉬기/거울] {STRATEGY_NAME.get(key, key)} 오늘 이미 거래/보유 - 오늘은 규칙을 적용하지 않음")
            res = "none"
        with _rest_lock:
            st["frozen"][key] = res
        _rest_save_state()
        if res != "none":
            logger.info(f"[쉬기/거울] {STRATEGY_NAME.get(key, key)} - 전일 지수 {pct:+.2f}% ≥ +{float(cfg['threshold_pct']):g}% → 오늘 {'쉬기(신규 매수 없음)' if res == 'rest' else '거울매매(반대 종목으로 진입)'}")
            _rest_summary_warning()
        return res
    except Exception as e:
        logger.debug(f"[쉬기/거울] 판정 실패(평소대로): {e}")
        return "none"


def _rest_block_reason(key: str, d: int = 0, topup: bool = False) -> Optional[str]:
    """쉬기 대상이면 신규 매수 차단 사유(아니면 None). topup=이미 보유한 방향의 수량 조절은 막지 않는다."""
    if topup:
        return None
    if _rest_mode_for(key) != "rest":
        return None
    if ("skip", key, d) not in _rest_seen:
        _rest_seen.add(("skip", key, d))
        _rest_log_event("rest_skip", key, signal_dir=int(d))
    pct = _rest_state.get("prev_pct")
    return f"전일 지수 {pct:+.2f}% 급등 다음날 쉬기 규칙 - 오늘 신규 매수 중지" if pct is not None else "전일 급등 다음날 쉬기 규칙 - 오늘 신규 매수 중지"


def _mirror_on(key: str, ledger: Optional[dict] = None) -> bool:
    return _rest_mode_for(key, ledger) == "mirror"


def _mx(key: str, d, ledger: Optional[dict] = None):
    """전략이 보는 논리 방향 ↔ 실제 주문 방향 변환. 거울매매 중이면 부호를 뒤집고, 아니면 그대로 돌려준다(0/None 은 그대로)."""
    return -d if (d and _mirror_on(key, ledger)) else d



# ---------------------------------------------------------------
# ⭐ 2026-12-07 신규: 늦은 시각 이후 신호 무시 필터 (대시보드 설정 late_cut, 기본 꺼짐. 변경은 최대 30초 안에 반영)
#   late_cut = {"enabled": false, "cutoff": "13:30", "exclude": [전략키...]}
#   cutoff(기본 13:30) 이후에는 신규 진입 신호를 무시한다(_risk_block_reason 에서 차단 - 모든 진입 경로가 거치는 관문).
#   - 이미 들고 있는 포지션의 청산·손절·익절·위험관리는 그대로 동작한다. 반대 신호로 청산한 뒤의 재진입은 막히므로, 그 경우 그날은 쉰다.
#   - 이미 보유한 방향의 수량 조절(topup)은 막지 않는다. 추가전략(xadd)은 이 관문을 거치지 않아 대상이 아니다.
#   - 가상매매(측정만) 전략에도 같이 적용된다. 막힌 신호는 rest_rule_log.jsonl 에 late_skip 으로 남는다.
#   비상용 환경변수 LATE_CUT=0|1 이 대시보드 값보다 우선한다.
# ---------------------------------------------------------------
LATE_CUT_DEFAULT = {"enabled": False, "cutoff": "13:30"}


def _late_cut_default() -> dict:
    return {**LATE_CUT_DEFAULT, "exclude": []}


def _late_cut_hhmm(v) -> Optional[str]:
    """"HH:MM"(09:00~15:30) 형식만 허용. 아니면 None."""
    if not isinstance(v, str) or len(v) != 5 or v[2] != ":" or not (v[:2].isdigit() and v[3:].isdigit()):
        return None
    hh, mm = int(v[:2]), int(v[3:])
    return v if (0 <= mm < 60 and "09:00" <= v <= "15:30") else None


def _sanitize_late_cut(raw) -> dict:
    """알 수 없는/범위 밖 값은 버리고 항상 유효한 late_cut 을 돌려준다(대시보드 서버의 같은 이름 함수와 규칙 동일)."""
    out = _late_cut_default()
    if not isinstance(raw, dict):
        return out
    if isinstance(raw.get("enabled"), bool):
        out["enabled"] = raw["enabled"]
    c = _late_cut_hhmm(raw.get("cutoff"))
    if c:
        out["cutoff"] = c
    ex = raw.get("exclude")
    if isinstance(ex, list):
        out["exclude"] = [k for k in ALL_LEDGER_KEYS if k in ex and k not in REST_RULE_EXEMPT_KEYS]
    return out


_late_cfg_cache = {"ts": 0.0, "val": None}


def _late_cut_cfg() -> dict:
    now = time.time()
    c = _late_cfg_cache
    if c["val"] is not None and now - c["ts"] < 5:
        return c["val"]
    try:
        v = _strategy_settings_cache.get("value")
        if v is None:
            v = _get_strategy_settings_raw()
        out = _sanitize_late_cut((v or {}).get("late_cut"))
    except Exception:
        out = _late_cut_default()
    _e = os.environ.get("LATE_CUT")
    if _e is not None:
        out["enabled"] = _e.strip().lower() in ("1", "true", "on", "yes")
    c["ts"], c["val"] = now, out
    return out


def _late_cut_block_reason(key: str, d: int = 0, topup: bool = False) -> Optional[str]:
    """cutoff 이후 신규 진입이면 차단 사유(아니면 None). 계산 실패 시 막지 않는다."""
    if topup:
        return None
    try:
        cfg = _late_cut_cfg()
        if not cfg["enabled"] or key in cfg["exclude"] or key in REST_RULE_EXEMPT_KEYS:
            return None
        if datetime.now(KST).strftime("%H:%M") < cfg["cutoff"]:
            return None
        if ("late", key, d) not in _rest_seen:
            _rest_seen.add(("late", key, d))
            _rest_log_event("late_skip", key, signal_dir=int(d), cutoff=cfg["cutoff"])
        return f"{cfg['cutoff']} 이후 신규 진입 무시 필터"
    except Exception:
        return None


_risk_state = {"date": None, "halted": {}, "combined": None, "reentry": {}, "streak": {}, "streak_halt": {}, "entry": {}, "acc": {}, "entries": {}, "pnl_day": {}}      # halted: {키: {pnl, lim, pct}} / combined: {pnl, lim, pct} / reentry: {키: {"1": 만료epoch, "-1": 만료epoch}}
_risk_lock = threading.RLock()
_risk_next_ts = 0.0
_risk_state_v = {"date": None}      # 가상매매 전용 상태(파일도 *_virtual.json)
_risk_next_ts_v = 0.0
_risk_err_ts = 0.0


def _risk_cfg() -> dict:
    """위험관리 설정. 설정 캐시만 읽어(원장 매도 처리 중 네트워크 지연 방지) 없으면 기본값(=전부 꺼짐)."""
    try:
        v = _strategy_settings_cache.get("value")
        if v is None:
            v = _get_strategy_settings_raw()
        return _sanitize_risk_guard((v or {}).get("risk_guard"))
    except Exception:
        return _default_risk_guard()


SW_COMBINED_EXEMPT_KEYS = ("swc", "swx", "sw1c", "sw1x", "sw2c", "sw2x", "sw3c", "sw3x", "sw4c", "sw4x", "xadd") + SWV_ALL_KEYS      # ⭐ 2026-11-15: SW 전 레그는 4개 합산 한도에서 제외(리포트: 합산 한도는 SW 레그에 적용하지 않음)
# ⭐ 2026-11-15: 위험관리 완전 제외는 C7 이 없는 A7b/A8p 단독 레그뿐(리포트 \"A7b·A8p 단독 레그에는 위험 관리를 적용하지 않습니다\").
#   C7 레그(swc·변형 c 레그·사전C7)는 일 손실 한도·재진입 금지·연속 손실·최소 보유를 설정값대로 적용한다(리포트 본표와 동일, 합산 한도만 제외).
SW_RISK_EXEMPT_KEYS = ("swx", "sw1x", "sw2x", "sw3x", "sw4x", "xadd") + tuple(f"sw{n}x" for n, _l, _h, _d in SWV_DEFS)


def _risk_eff(rg: dict, key: str, field: str) -> float:
    """전략의 유효값: 개별값(있으면, 0 포함) → 전체값 순."""
    if key in SW_RISK_EXEMPT_KEYS:
        return 0
    if key == "c7" and field == "reentry_min":              # ⭐ 2026-11-14: C7 재진입 선택(손실 청산 후 같은 방향 재진입 금지 분)
        _lm = _c7_re_cfg().get("loss_min", -1)
        if _lm >= 0:
            return _lm
    one = (rg.get("per_strategy") or {}).get(key) or {}
    if field in one:
        return one[field]
    return (rg.get("global") or {}).get(field) or 0


def _risk_included(rg: dict, key: str) -> bool:
    if key in SW_COMBINED_EXEMPT_KEYS:
        return False
    return ((rg.get("per_strategy") or {}).get(key) or {}).get("combined", True) is not False


def _risk_load_state(today_str: str) -> dict:
    global _risk_state, _risk_state_v
    if _virt_on():
        with _risk_lock:
            if _risk_state_v.get("date") != today_str:
                _risk_state_v = _risk_read_state(today_str, _virt_file(RISK_STATE_FILE))
            return _risk_state_v
    with _risk_lock:
        if _risk_state.get("date") == today_str:
            return _risk_state
        for _k in list((_risk_state.get("halted") or {}).keys()):      # 새 날: 전날 경고 해제
            _set_warning("riskloss:" + _k, None)
        _set_warning("riskloss:__combined__", None)
        for _k in list((_risk_state.get("streak_halt") or {}).keys()):
            _set_warning("riskstreak:" + _k, None)
        _risk_state = _risk_read_state(today_str, RISK_STATE_FILE)
        return _risk_state


def _virt_file(path: str) -> str:
    root, ext = os.path.splitext(path)
    return root + "_virtual" + ext


def _risk_read_state(today_str: str, path: str) -> dict:
        st = {"date": today_str, "halted": {}, "combined": None, "reentry": {}, "streak": {}, "streak_halt": {}, "entry": {}, "acc": {}, "entries": {}, "pnl_day": {}}
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if raw.get("date") == today_str:
                    if isinstance(raw.get("halted"), dict):
                        st["halted"] = {k: v for k, v in raw["halted"].items() if k in ALL_LEDGER_KEYS and isinstance(v, dict)}
                    if isinstance(raw.get("combined"), dict):
                        st["combined"] = raw["combined"]
                    if isinstance(raw.get("reentry"), dict):
                        for k, dd in raw["reentry"].items():
                            if k in ALL_LEDGER_KEYS and isinstance(dd, dict):
                                st["reentry"][k] = {x: float(y) for x, y in dd.items() if x in ("1", "-1") and isinstance(y, (int, float))}
                    if isinstance(raw.get("streak"), dict):
                        st["streak"] = {k: int(v) for k, v in raw["streak"].items() if k in ALL_LEDGER_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool)}
                    if isinstance(raw.get("streak_halt"), dict):
                        st["streak_halt"] = {k: v for k, v in raw["streak_halt"].items() if k in ALL_LEDGER_KEYS and isinstance(v, dict)}
                    if isinstance(raw.get("entry"), dict):
                        st["entry"] = {k: float(v) for k, v in raw["entry"].items() if k in ALL_LEDGER_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool)}
                    if isinstance(raw.get("acc"), dict):
                        st["acc"] = {k: float(v) for k, v in raw["acc"].items() if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}
                    if isinstance(raw.get("pnl_day"), dict):      # ⭐ 2026-12-05: 규칙 A 용 오늘 전략별 누적 실현손익
                        st["pnl_day"] = {k: float(v) for k, v in raw["pnl_day"].items() if k in ALL_LEDGER_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool)}
                    if isinstance(raw.get("entries"), dict):      # ⭐ 2026-11-24: 오늘 전략별 진입 방향 기록(+1 KODEX200 / -1 인버스, 진입 순서대로)
                        for k, lst in raw["entries"].items():
                            if k in ALL_LEDGER_KEYS and isinstance(lst, list):
                                st["entries"][k] = [int(x) for x in lst if isinstance(x, int) and not isinstance(x, bool) and x in (1, -1)]
                    for f in ("done", "acc_cost"):      # 채택 옵션 판정용(재시작해도 유지)
                        if isinstance(raw.get(f), dict):
                            st[f] = raw[f]
        except Exception as e:
            logger.warning(f"[위험관리] 상태 파일 읽기 실패(오늘 중지/재진입금지 목록 없이 시작): {e}")
        return st


def _risk_save_state() -> None:
    try:
        with _risk_lock:
            path, state = (_virt_file(RISK_STATE_FILE), _risk_state_v) if _virt_on() else (RISK_STATE_FILE, _risk_state)
            _atomic_write_text(path, json.dumps(state, ensure_ascii=False))
    except Exception as e:
        logger.warning(f"[위험관리] 상태 파일 저장 실패(메모리 상태는 유지): {e}")


def _entry_limit_cfg() -> dict:
    """매수(진입) 횟수 제한 설정(검증된 값). 설정 캐시만 읽는다(원장 처리 중 네트워크 지연 방지). 없으면 기본값."""
    try:
        v = _strategy_settings_cache.get("value")
        if v is None:
            v = _get_strategy_settings_raw()
        return _sanitize_entry_limit((v or {}).get("entry_limit"))
    except Exception:
        return _sanitize_entry_limit(None)


def _entry_limit_blocked(entries: list, scope: str, n: int, d: int) -> Optional[str]:
    """오늘 이 전략의 진입 기록(entries: +1/-1 을 진입 순서대로)으로 방향 d 의 새 진입이 제한에 걸리는지 본다. 걸리면 사유, 아니면 None.
    scope: all(합산) / same(같은 방향 N회, 방향별 각각) / opposite(직전 진입과 반대 방향으로의 전환 N회). 순수 함수."""
    side = "KODEX200" if d > 0 else "인버스"
    if scope == "same":
        c = sum(1 for x in entries if x == d)
        if c >= n:
            return f"같은 방향({side}) 매수 {c}/{n}회 도달"
    elif scope == "opposite":
        flips = sum(1 for i in range(1, len(entries)) if entries[i] != entries[i - 1])
        if entries and d != entries[-1] and flips >= n:
            return f"다른 방향({side})으로 바꿔 매수 {flips}/{n}회 도달"
    else:
        c = len(entries)
        if c >= n:
            return f"모든 방향 합산 매수 {c}/{n}회 도달"
    return None


def _entry_limit_block_reason(key: str, d: int, st: dict, topup: bool = False) -> Optional[str]:
    """매수(진입) 횟수 제한에 걸리면 차단 사유. topup=True(이미 그 방향을 보유 중인 포지션의 수량 조절)면 새 진입이 아니므로 막지 않는다."""
    if topup:
        return None
    cfg = _entry_limit_eff(_entry_limit_cfg(), key)      # ⭐ 2026-11-24(2): 전략별 개별값 → 전체값 순
    if not cfg.get("enabled"):
        return None
    entries = list((st.get("entries") or {}).get(key) or [])
    why = _entry_limit_blocked(entries, cfg["scope"], int(cfg["max_entries"]), d)
    return f"매수 횟수 제한: {why} - 오늘 신규 매수 중지" if why else None


_risk_fail_alerted = set()


ADOPTED_OPTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "adopted_options.json")


def _adopted_opts() -> dict:
    """python checks.py adopt 가 만든 채택 결과. 파일이 없으면 제한 없음, 손상되면 예외(호출부에서 신규 진입 차단)."""
    if not os.path.exists(ADOPTED_OPTS_FILE):
        return {}
    with open(ADOPTED_OPTS_FILE, encoding="utf-8") as f:
        return json.load(f)


_unverified_warned: set = set()


def _adopted_unverified(key: str) -> Optional[str]:
    """판정(재현)과 다른 설정이면 그 이유. 재현은 거울매매 없음 · 방향 follow · 기본 2개 조합 · A2 파라미터를 전제한다."""
    if _mirror_on(key):
        return "거울매매"
    cfg = get_strategy_settings()
    if key == AMOM_KEY and _sanitize_amom_params(cfg.get("amom_params")) != AMOM_PARAMS_DEFAULT:
        return "A 모멘텀 파라미터 변경"
    if key == PAIR_KEY and set(cfg.get("pair_keys") or PAIR_KEYS_DEFAULT) != set(PAIR_KEYS_DEFAULT):
        return "2개 조합 구성 변경"
    if key in STRATEGY_KEYS:
        direction = (cfg.get("directions") or {}).get(key)
    else:
        direction = cfg.get({CONSENSUS_KEY: "consensus_direction", PAIR_KEY: "pair_direction",
                             SIMILARITY_KEY: "similarity_direction"}.get(key, ""))
    return "매매 방향 변경" if direction not in (None, TRADE_DIRECTION_FOLLOW) else None


def _adopted_verified(key: str) -> bool:
    """검증한 설정 그대로일 때만 True. 다르면 하루 한 번 알리고 채택 옵션·추격금지를 적용하지 않는다."""
    why = _adopted_unverified(key)
    if not why:
        return True
    sig = (datetime.now(KST).date().isoformat(), key, why)
    if sig not in _unverified_warned:
        _unverified_warned.add(sig)
        msg = f"{STRATEGY_NAME.get(key, key)}: {why} - 검증한 설정과 달라 채택 옵션·추격금지를 적용하지 않습니다"
        logger.warning(f"[채택옵션] {msg}")
        notify_alert("warning", msg)
    return False


def _amom_chase_adopted() -> bool:
    try:
        return _adopted_opts().get("amom_chase", False) is True and _adopted_verified(AMOM_KEY)      # 판정 통과 기록이 있을 때만
    except Exception as e:
        logger.warning(f"[채택옵션] 파일 읽기 실패 - 추격금지는 켠 채로 둡니다: {e}")
        return True


def _adopted_chase(key: str) -> bool:
    try:
        return key in (_adopted_opts().get("chase") or []) and _adopted_verified(key)
    except Exception as e:
        logger.warning(f"[채택옵션] 파일 읽기 실패 - 추격금지는 켠 채로 둡니다: {e}")
        return True


def _chase_now() -> bool:
    """지수가 당일 첫 값보다 100bp 이상 올라 있는지(재현의 추격금지와 같은 기준)."""
    pts = _load_similarity_history(datetime.now(KST).date().isoformat()).get("points") or []
    xs = [float(p["idx"]) for p in pts if p.get("idx")]
    return bool(xs) and (xs[-1] / xs[0] - 1.0) * 10000.0 >= 100.0 - 1e-9


def _adopted_block_reason(key: str, d: int, hhmm: str, entries, done=None) -> Optional[str]:
    """전략별 채택 옵션 전체(실매매·가상매매 공통). opt 순서는 analysis.GRID 와 같다.
    done = 오늘 청산 완료 거래 [방향, 손익원, 원가원, 청산 "HH:MM"] (청산 순)."""
    data = _adopted_opts()
    # amom·조합4개 레그는 신호 단계에서 추격금지를 적용하므로 여기서는 제외
    chase = d > 0 and key not in (AMOM_KEY, S15M_KEY) + S15_B_LEG_KEYS and key in (data.get("chase") or [])
    opt = (data.get("strategies") or {}).get(key)
    if not (chase or opt) or not _adopted_verified(key):
        return None
    if chase and _chase_now():
        return "채택 옵션: 추격금지(지수 +1% 이상)"
    if not opt:
        return None
    side, start, end, most = opt[:4]
    if side != "양방향" and (d > 0) != (side == "KODEX200만"):
        return f"채택 옵션: {side}"
    if (start and hhmm < start) or (end and hhmm >= end):
        return f"채택 옵션: 신규 진입 시간({start or '처음'}~{end or '끝'}) 밖"
    if most and len(entries or []) >= most:
        return f"채택 옵션: 하루 {most}회 매수 완료"
    stop, streak, wait = (list(opt[4:7]) + [None] * 3)[:3]
    done = done or []
    mins = lambda s: int(s[:2]) * 60 + int(s[3:5])
    if stop and done and sum(x[1] for x in done) <= -max(x[2] for x in done) * stop / 100:
        return f"채택 옵션: 일 손실 {stop}% 도달"
    if streak and any(all(x[1] < 0 for x in done[i:i + streak]) for i in range(len(done) - streak + 1)):
        return f"채택 옵션: 연속 손실 {streak}회"
    if wait and any(x[1] < 0 and x[0] == d and mins(hhmm) - mins(x[3]) < wait for x in done):
        return f"채택 옵션: 손실 후 {wait}분 재진입금지"
    return None


FILTER_FLOW_SAME = True      # 필터1: 개인 수급과 지수가 같은 방향이면 신규 진입 건너뜀
FILTER_CONS_IDX = True       # 필터2: 3개 이상 조합의 합의가 새로 생길 때 지수가 반대로 갔으면 진입 금지
FILTER_WINDOW_SEC = 30 * 60


def _win_change(points: list, t: int, field: str) -> Optional[float]:
    """t 까지 최근 FILTER_WINDOW_SEC 동안의 field 증감. 창 시작 전 표본이 없으면 당일 첫 값 기준. 자료가 없으면 None."""
    base = first = now = None
    for p in points:
        v = p.get(field)
        if v is None or (field == "idx" and not v):
            continue
        ts = _secs(p["t"])
        if ts > t:
            break
        first = v if first is None else first
        if ts <= t - FILTER_WINDOW_SEC:
            base = v
        now = v
    return None if now is None else float(now) - float(first if base is None else base)


def _flow_same(points: list, t: int) -> bool:
    """필터1: 개인 누적 순매수 증감과 지수 증감의 부호가 같으면 True."""
    if not FILTER_FLOW_SAME:
        return False
    p, x = _win_change(points, t, "prsn"), _win_change(points, t, "idx")
    return p is not None and x is not None and p * x > 0


def _idx_against(points: list, t: int, d: int) -> bool:
    x = _win_change(points, t, "idx")
    return x is not None and x * d < 0


def _cons_vetoed(target, points: list, t: int, d: int) -> bool:
    """필터2: target(시각) 이 d 로 이어진 합의가 처음 생긴 시각을 찾아, 그때 직전 30분 지수가 반대였으면 True.
    한 번 막힌 합의는 끊겼다가 다시 생기기 전까지 계속 막힌다."""
    if not FILTER_CONS_IDX or not d:
        return False
    t0 = t
    while t0 - 60 >= 9 * 3600 and target(t0 - 60) == d:
        t0 -= 60
    return _idx_against(points, t0, d)


def _flow_block_reason(key: str, d: int) -> Optional[str]:
    """실매매·가상매매 신규 진입 직전 필터1. 같은 방향을 이미 보유 중이면(수량 추가) 대상이 아니다."""
    if not FILTER_FLOW_SAME:
        return None
    try:
        held = _load_strategy_ledger()["strategies"].get(key, {}).get("kospi200" if d > 0 else "inverse", {}).get("qty")
        if held:
            return None
        now = datetime.now(KST)
        pts = _load_similarity_history(now.date().isoformat()).get("points") or []
        if _flow_same(pts, now.hour * 3600 + now.minute * 60 + now.second):
            return "개인 수급과 지수가 같은 방향(최근 30분) - 신규 진입 건너뜀"
    except Exception as e:
        logger.warning(f"[필터] 개인·지수 방향 확인 실패 → 신규 진입 차단: {e}")
        return "개인·지수 필터 확인 실패로 신규 진입 차단"
    return None


def _risk_block_reason(key: str, d: int, topup: bool = False) -> Optional[str]:
    """신규 진입 차단 사유(없으면 None). d: +1 KODEX200 / -1 인버스. 가상매매는 대상 아님. 계산 실패 시 신규 진입을 막는다(청산에는 영향 없음).
    ⭐ 2026-11-24: 마지막에 매수(진입) 횟수 제한도 점검한다. topup=True 는 이미 보유 중인 방향의 수량 조절 매수(횟수 제한 대상 아님)."""
    if not topup:
        _rr_flow = _flow_block_reason(key, d)
        if _rr_flow:
            return _rr_flow
    _rr_rest = _rest_block_reason(key, d, topup)      # ⭐ 2026-12-06: 전일 급등 다음날 쉬기(가상매매 적용 여부는 설정 apply_virtual)
    if _rr_rest:
        return _rr_rest
    _rr_late = _late_cut_block_reason(key, d, topup)  # ⭐ 2026-12-07: 늦은 시각 이후 신규 진입 무시
    if _rr_late:
        return _rr_late
    try:
        rg = _risk_cfg()
        st = _risk_load_state(datetime.now(KST).date().isoformat())
        if key in st["halted"] and _risk_eff(rg, key, "loss_pct") > 0:
            return "당일 손실 한도 도달로 오늘 신규 진입 중지"
        if key in st["streak_halt"] and _risk_eff(rg, key, "streak_n") > 0:
            return f"연속 손실 청산 {int(_risk_eff(rg, key, 'streak_n'))}회 도달로 오늘 종료(신규 진입 중지)"
        if st["combined"] and (rg["global"].get("combined_pct") or 0) > 0 and _risk_included(rg, key):
            return "합산 손실 한도 도달로 오늘 신규 진입 중지"
        until = float(((st["reentry"].get(key) or {}).get(str(d))) or 0)
        if until > time.time() and _risk_eff(rg, key, "reentry_min") > 0:
            return f"손실 청산 후 같은 방향 재진입금지 중({datetime.fromtimestamp(until, KST).strftime('%H:%M')}까지)"
        if not topup:
            _ad = _adopted_block_reason(key, d, datetime.now(KST).strftime("%H:%M"), (st.get("entries") or {}).get(key),
                                       (st.get("done") or {}).get(key))
            if _ad:
                return _ad
        _el = _entry_limit_block_reason(key, d, st, topup)      # ⭐ 2026-11-24: 매수(진입) 횟수 제한
        if _el:
            return _el
    except Exception as e:
        logger.warning(f"[위험관리] 진입 점검 실패 → 신규 진입 차단: {e}")
        day = datetime.now(KST).date().isoformat()
        if day not in _risk_fail_alerted:
            _risk_fail_alerted.add(day)
            notify_alert("error", f"위험관리 점검 실패로 신규 진입 차단: {e}")
        return "위험관리 점검 실패로 신규 진입 차단"
    return None


def _risk_entry_blocked(key: str, d: int) -> bool:
    return _risk_block_reason(key, d) is not None


def _risk_note_loss_exit(key: str, sym_key: str) -> None:
    """손실로 청산된 (전략, 방향)의 재진입금지 만료 시각을 기록한다(_ledger_sell 에서 realized < 0 일 때 호출). 예외는 삼킨다."""
    try:
        rg = _risk_cfg()
        mins = int(_risk_eff(rg, key, "reentry_min") or 0)
        if mins <= 0:
            return
        d = 1 if sym_key == "kospi200" else -1
        st = _risk_load_state(datetime.now(KST).date().isoformat())
        with _risk_lock:
            st["reentry"].setdefault(key, {})[str(d)] = time.time() + mins * 60
        _risk_save_state()
        logger.info(f"[위험관리] {STRATEGY_NAME.get(key, key)} {'KODEX200' if d > 0 else '인버스'} 손실 청산 - 같은 방향 재진입금지 {mins}분")
    except Exception as e:
        logger.debug(f"[위험관리] 재진입금지 기록 실패(무시): {e}")


def _risk_note_entry(key: str, sym_key: Optional[str] = None) -> None:
    """보유 0 → 매수로 새 진입이 원장에 반영될 때 호출(_ledger_buy). 예외는 삼킨다.
    ① (2026-11-24) 매수(진입) 횟수 제한용으로 오늘 이 전략의 진입 방향(+1 KODEX200 / -1 인버스)을 순서대로 기록한다(제한이 꺼져 있어도 기록 - 중간에 켜도 횟수가 맞도록).
    ② 최소 보유 판정용 진입 시각을 기록한다."""
    try:
        st = _risk_load_state(datetime.now(KST).date().isoformat())
        changed = False
        if sym_key in ("kospi200", "inverse"):
            d = 1 if sym_key == "kospi200" else -1
            with _risk_lock:
                ent = st.setdefault("entries", {}).setdefault(key, [])
                ent.append(d)
                entries = list(ent)
            changed = True
            cfg = _entry_limit_eff(_entry_limit_cfg(), key)      # ⭐ 2026-11-24(2): 전략별 개별값 → 전체값 순
            if cfg.get("enabled"):
                probe = -d if cfg["scope"] == "opposite" else d      # 다음 진입이 제한에 걸리는지 미리 본다(opposite 는 반대 방향 전환이 대상)
                why = _entry_limit_blocked(entries, cfg["scope"], int(cfg["max_entries"]), probe)
                logger.info(f"[매수 횟수 제한] {STRATEGY_NAME.get(key, key)} 오늘 {len(entries)}번째 진입({'KODEX200' if d > 0 else '인버스'})"
                            + (f" - {why}: 이후 해당 신규 매수는 중지" if why else ""))
        rg = _risk_cfg()
        if int(_risk_eff(rg, key, "min_hold_min") or 0) > 0:
            with _risk_lock:
                st["entry"][key] = time.time()
            changed = True
        if changed:
            _risk_save_state()
    except Exception as e:
        logger.debug(f"[위험관리] 진입 기록 실패(무시): {e}")


def _risk_note_sell(key: str, sym_key: str, realized: float, closed: bool, cost: float = 0.0) -> None:
    """원장 매도 반영 시 호출(_ledger_sell). 한 번의 진입~전량 청산 손익을 모아 연속 손실 횟수를 센다(손실 +1, 이익 → 0). 예외는 삼킨다."""
    try:
        st = _risk_load_state(datetime.now(KST).date().isoformat())
        ak = f"{key}|{sym_key}"
        msg = None
        with _risk_lock:
            st["acc"][ak] = float(st["acc"].get(ak, 0.0)) + float(realized)
            st.setdefault("pnl_day", {})[key] = float(st["pnl_day"].get(key, 0.0)) + float(realized)      # ⭐ 2026-12-05: 규칙 A - 그날 전략별 누적 실현손익(부분 매도 포함)
            costs = st.setdefault("acc_cost", {})
            costs[ak] = float(costs.get(ak, 0.0)) + float(cost)
            if not closed:
                return
            total = st["acc"].pop(ak, 0.0)
            st.setdefault("done", {}).setdefault(key, []).append(
                [1 if sym_key == "kospi200" else -1, total, costs.pop(ak, 0.0), datetime.now(KST).strftime("%H:%M")])
            st["entry"].pop(key, None)
            n_lim = int(_risk_eff(_risk_cfg(), key, "streak_n") or 0)
            if n_lim > 0:
                if total < 0:
                    st["streak"][key] = int(st["streak"].get(key, 0)) + 1
                    if st["streak"][key] >= n_lim and key not in st["streak_halt"]:
                        if _streak_pf_exempt(key, st["pnl_day"].get(key, 0.0)):      # ⭐ 2026-12-05: 규칙 A - 누적 실현손익이 + 인 동안은 종료하지 않는다(연속 횟수는 계속 센다)
                            logger.info(f"[위험관리] 규칙 A: {STRATEGY_NAME.get(key, key)} 손실 청산 {st['streak'][key]}회 연속이지만 오늘 누적 실현손익 {st['pnl_day'].get(key, 0.0):+,.0f}원 > 0 - 종료 유예")
                        else:
                            st["streak_halt"][key] = {"n": st["streak"][key], "lim": n_lim}
                            msg = f"{STRATEGY_NAME.get(key, key)} 손실 청산 {st['streak'][key]}회 연속(한도 {n_lim}회) - 오늘 신규 진입 종료"
                elif total > 0:
                    st["streak"][key] = 0
        _risk_save_state()
        if msg and not _virt_on():
            logger.warning(f"[위험관리] {msg}")
            _set_warning("riskstreak:" + key, msg)
            threading.Thread(target=notify_alert, args=("warning", msg), daemon=True).start()
    except Exception as e:
        logger.debug(f"[위험관리] 연속 손실 집계 실패(무시): {e}")


def _risk_minhold_remaining(key: str) -> float:
    """진입 후 최소 보유 시간이 아직 남은 초(없거나 꺼짐/진입 시각 불명이면 0). 계산 실패 시 0(보류하지 않음)."""
    try:
        mins = int(_risk_eff(_risk_cfg(), key, "min_hold_min") or 0)
        if mins <= 0:
            return 0.0
        st = _risk_load_state(datetime.now(KST).date().isoformat())
        ts = float((st.get("entry") or {}).get(key) or 0)
        if ts <= 0:
            return 0.0
        return max(0.0, ts + mins * 60 - time.time())
    except Exception:
        return 0.0


def _risk_base_krw(key: Optional[str]) -> float:
    """1회 진입금액(원) = 고정수량 x KODEX200 현재가. key=None 이면 일괄 수량. 가격/수량이 없으면 0(한도 판정 안 함)."""
    px = _last_prices.get("kospi200")
    if not px:
        return 0.0
    try:
        qty = int(get_trade_qty(KOSPI200_SYMBOL, key=key)) if key else int(get_trade_qty(KOSPI200_SYMBOL))
        qm = (V_VARIANTS.get(key) or {}).get("qty_mult") if key else None
        q = _scaled_qty(qty, float(qm)) if qm else qty
        return float(px) * q if q > 0 else 0.0
    except Exception:
        return 0.0


def _risk_flatten(kis, ledger: dict, keys, why: str) -> dict:
    """keys 전략의 보유(KODEX200/인버스)를 청산한다. 미확정 주문이 있는 전략은 건너뛴다(다음 점검에서 재시도). 최신 원장을 돌려준다."""
    pending_keys = {p.get("key") for p in (ledger.get("pending") or [])}
    if any(k in pending_keys for k in keys):
        _settle_pending_orders(kis)
        ledger = _load_strategy_ledger()
        pending_keys = {p.get("key") for p in (ledger.get("pending") or [])}
    for k in keys:
        if k in pending_keys:
            continue
        for sk, d in (("kospi200", 1), ("inverse", -1)):
            if ledger["strategies"][k][sk]["qty"] > 0:
                if not _b8b_close(kis, d, why, key=k):
                    logger.warning(f"[{STRATEGY_NAME.get(k, k)}] {why} 청산 체결 미확인 - 다음 점검에서 다시 시도")
                ledger = _load_strategy_ledger()
    return ledger


def _risk_guard_tick_impl(kis) -> None:
    global _risk_next_ts, _risk_next_ts_v
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    hhmm = now.strftime("%H:%M")
    if hhmm < "09:01" or hhmm >= INTRADAY_FINAL_SELL_TIME:      # 15:25부터는 전량청산이 처리한다
        return
    if time.time() < (_risk_next_ts_v if _virt_on() else _risk_next_ts):
        return
    if _virt_on():
        _risk_next_ts_v = time.time() + RISK_CHECK_SEC
    else:
        _risk_next_ts = time.time() + RISK_CHECK_SEC
    rg = _risk_cfg()
    g = rg["global"]
    any_loss = (g.get("loss_pct") or 0) > 0 or any((v.get("loss_pct") or 0) > 0 for v in rg["per_strategy"].values())
    comb_pct = 0 if _virt_on() else (g.get("combined_pct") or 0)      # 합산 한도는 실매매 전용
    if not (any_loss or comb_pct > 0):
        return                                                  # 위험관리 설정이 전혀 없으면 원장도 읽지 않는다
    if _market_halted():          # 위험관리 청산은 '매매 중지' 중에도 동작한다
        return
    today_str = now.date().isoformat()
    st = _risk_load_state(today_str)
    ledger = _load_strategy_ledger()
    held_syms = {sk for k in ALL_LEDGER_KEYS if k in ledger["strategies"] for sk in ("kospi200", "inverse") if ledger["strategies"][k][sk]["qty"] > 0}
    if not _last_prices.get("kospi200"):
        held_syms.add("kospi200")                               # 1회 진입금액 계산용 기준 가격
    for sk in held_syms:                                        # 보유 종목 현재가만 조회
        symbol = KOSPI200_SYMBOL if sk == "kospi200" else INVERSE_SYMBOL
        try:
            out = (_get_price_quick(kis, symbol).get("output", {}) or {})
            px = float(out.get("stck_prpr", 0)) or None
        except Exception as e:
            logger.debug(f"[위험관리] {symbol} 현재가 조회 실패(이번 점검 건너뜀): {e}")
            px = None
        if px:
            _last_prices[sk] = px

    # ① 전략별 한도
    for key in ALL_LEDGER_KEYS:
        if key not in ledger["strategies"] or key in st["halted"]:
            continue
        pct = float(_risk_eff(rg, key, "loss_pct") or 0)
        if pct <= 0:
            continue
        base = _risk_base_krw(key)
        if base <= 0:
            continue
        pnl = _strategy_pnl(ledger, key)
        lim = base * pct / 100.0
        if pnl > -lim:
            continue
        name = STRATEGY_NAME.get(key, key)
        msg = f"{name} 당일 손실 한도 -{pct:g}% 도달(손익 {pnl:,.0f}원 ≤ -{lim:,.0f}원) - 보유 청산 + 오늘 신규 진입 중지"
        logger.warning(f"[위험관리] {msg}")
        with _risk_lock:
            st["halted"][key] = {"pnl": round(pnl), "lim": round(lim), "pct": pct}
        _risk_save_state()
        if not _virt_on():
            _set_warning("riskloss:" + key, msg)
            notify_alert("warning", msg)

    # ③ 합산한도 (합산 포함 전략들의 당일 손익 합계)
    if comb_pct > 0 and not st["combined"]:
        keys = [k for k in ALL_LEDGER_KEYS if k in ledger["strategies"] and _risk_included(rg, k)]
        base = _risk_base_krw(None)
        if keys and base > 0:
            total = sum(_strategy_pnl(ledger, k) for k in keys)
            lim = base * comb_pct / 100.0
            if total <= -lim:
                msg = f"합산 당일 손실 한도 -{comb_pct:g}% 도달(합계 {total:,.0f}원 ≤ -{lim:,.0f}원, 대상 {len(keys)}개 전략) - 전부 청산 + 오늘 신규 진입 중지"
                logger.warning(f"[위험관리] {msg}")
                with _risk_lock:
                    st["combined"] = {"pnl": round(total), "lim": round(lim), "pct": comb_pct}
                _risk_save_state()
                _set_warning("riskloss:__combined__", msg)
                notify_alert("warning", msg)

    # 중지된 전략의 잔여 보유 청산(체결 미확인이면 다음 점검에서 반복)
    flat_keys = [k for k in ALL_LEDGER_KEYS if k in ledger["strategies"]
                 and ((k in st["halted"] and float(_risk_eff(rg, k, "loss_pct") or 0) > 0)
                      or (st["combined"] and comb_pct > 0 and _risk_included(rg, k)))]
    flat_keys = [k for k in flat_keys if any(ledger["strategies"][k][sk]["qty"] > 0 for sk in ("kospi200", "inverse"))]
    if flat_keys:
        ledger = _risk_flatten(kis, ledger, flat_keys, "위험관리청산")
        try:
            _push_strategy_summary()
        except Exception as e:
            logger.debug(f"[위험관리] 전략 요약 갱신 실패(무시): {e}")


def _risk_guard_tick_guarded(kis) -> None:
    """위험관리 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 반복되지 않게 30초 쉰다."""
    global _risk_err_ts
    if time.time() - _risk_err_ts < 30:
        return
    try:
        _risk_guard_tick_impl(kis)
    except Exception as e:
        _risk_err_ts = time.time()
        logger.error(f"[위험관리] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"위험관리 처리 실패: {e}")
    _virtual_tick_guarded(_risk_guard_tick_impl, "위험관리", kis)



# ---------------------------------------------------------------
# ⭐ 2026-10-11 신규: A10b 신고·신저 근접 + 3표 중 2표 일치 (정의는 상단 A10B_* 상수 주석 참조)
# B8b와 같은 뼈대: 1분 표본 이력(_load_similarity_history)에서 읽고, 신호 계산(_a10b_signal)은 순수 함수.
# 주문(_b8b_open/_b8b_close)은 key=A10B_KEY로 재사용한다(전용 원장 a10b).
# ---------------------------------------------------------------
A10B_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "a10b_state.json")
_a10b_state = {"date": None, "done": {}}    # done: {"HH:MM:SS": 결과 요약} - 이미 처리한 평가 시각(재시작해도 중복 주문 방지)
_a10b_retry_after = 0.0
_a10b_alerted = set()


def _a10b_slots(interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초 단위, 자정 기준): 첫 평가(기본 A10B_FIRST_EVAL)부터 interval_min(기본 A10B_INTERVAL_MIN)분마다, 마지막 평가 시각 이하까지."""
    interval_min = A10B_INTERVAL_MIN if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or A10B_FIRST_EVAL) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(A10B_LAST_EVAL), max(int(interval_min), 1) * 60
    while t <= last:
        slots.append(t)
        t += step
    return slots


def _a10b_load_state(today_str: str) -> dict:
    global _a10b_state
    if _a10b_state.get("date") == today_str:
        return _a10b_state
    st = {"date": today_str, "done": {}}
    try:
        if os.path.exists(A10B_STATE_FILE):
            with open(A10B_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[A10b] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"A10b 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[A10b] 상태 복원 실패(빈 상태로 시작): {e}")
    _a10b_state = st
    return st


def _a10b_mark_done(slot_sec: int, result: str, save: bool = True) -> None:
    _a10b_state["done"][_b8b_hms(slot_sec)] = result
    if not save:
        return
    try:
        _atomic_write_json(A10B_STATE_FILE, _a10b_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[A10b] 상태 저장 실패(무시): {e}")


def _a10b_signal(points: list, t_sec: int, tol: float = None, interval_min: int = None,
                 min_votes: int = None, gap_hold_sec: int = None, open_shift_sec: int = 0) -> dict:
    """평가 시각 t_sec(자정 기준 초, 반드시 표본 시각)의 A10b 신호를 계산한다.
    반환 dict: d(+1 롱 / -1 인버스 / None 무신호), why, p, hi, lo, dp, df, do, u(상승 표), dn(하락 표),
    late_open(첫 유효 표본이 09:01 이후), gap(변화 측정 구간의 표본 공백으로 보류).
    명세 대응: 지수는 \"분 단위\"(분 안의 마지막 표본, 표본 없는 분은 직전 값)로 보고, hi/lo는 09:00~현재 분의 분 단위 최대/최소.
    표 = [sign(Δ기관), sign(Δ외국인), -sign(Δ개인)], Δ = 현재 분 누적 - (현재 분 - I분)의 누적. 0은 기권.
    전일값 그대로인 시초 표본(stale_idx)은 제외 / 첫 표본 이전 시각의 누적은 첫 표본 값(=첫 점 기준 0 리베이스)."""
    tol = A10B_TOL if tol is None else tol
    interval_min = A10B_INTERVAL_MIN if interval_min is None else interval_min
    min_votes = A10B_MIN_VOTES if min_votes is None else min_votes
    gap_hold_sec = A10B_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "why": "", "p": None, "hi": None, "lo": None, "dp": None, "df": None, "do": None,
           "u": None, "dn": None, "late_open": False, "gap": False}
    pts = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if 9 * 3600 <= ts <= t_sec:
            pts.append((ts, pt))
    pts.sort(key=lambda x: x[0])
    valid = [(ts, pt) for ts, pt in pts if pt.get("idx") is not None and not pt.get("stale_idx")]
    if not valid:
        res["why"] = "유효한 지수 표본 없음"
        return res
    if valid[-1][0] != t_sec:
        res["why"] = "평가 시각 표본에 지수 값이 없음"
        return res
    first_ts = valid[0][0]
    res["late_open"] = first_ts > _secs("09:01:00") + int(open_shift_sec)
    lb_sec = t_sec - int(interval_min) * 60
    if gap_hold_sec and gap_hold_sec > 0:
        for (a, _), (b, _) in zip(valid, valid[1:]):
            if b >= lb_sec and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res

    # 분 단위 지수: 분 안의 마지막 표본 값. hi/lo/p는 이 분 단위 값으로 구한다.
    by_min = {}
    for ts, pt in valid:
        by_min[ts // 60] = float(pt["idx"])
    p = float(valid[-1][1]["idx"])
    hi, lo = max(by_min.values()), min(by_min.values())
    res.update({"p": p, "hi": hi, "lo": lo})
    near_hi = p >= hi * (1 - tol)
    near_lo = p <= lo * (1 + tol)

    cur_min = t_sec // 60

    def val_at_min(field: str, minute: int):
        """분 minute의 값 = 그 분 끝까지의 마지막 표본(없으면 직전 값 forward-fill, 첫 표본 이전이면 첫 표본 값)."""
        series = [(ts, pt[field]) for ts, pt in pts if ts >= first_ts and pt.get(field) is not None]
        if not series:
            return None
        lim = (minute + 1) * 60
        before = [v for ts, v in series if ts < lim]
        return before[-1] if before else series[0][1]

    def sign(x):
        return (x > 0) - (x < 0)

    deltas = {}
    for name, field in (("dp", "prsn"), ("df", "frgn"), ("do", "orgn")):
        v1, v0 = val_at_min(field, cur_min), val_at_min(field, cur_min - int(interval_min))
        deltas[name] = None if (v1 is None or v0 is None) else v1 - v0
    res.update(deltas)
    votes = [sign(deltas["do"]) if deltas["do"] is not None else 0,       # 기관
             sign(deltas["df"]) if deltas["df"] is not None else 0,       # 외국인
             -sign(deltas["dp"]) if deltas["dp"] is not None else 0]      # 개인반전(개인이 늘리면 하락 표)
    u, dn = votes.count(1), votes.count(-1)
    res.update({"u": u, "dn": dn})
    if near_hi and u >= min_votes:                  # 롱 조건을 먼저 확인
        res["d"] = 1
        res["why"] = f"신고가 근접(p {p:.2f}/고 {hi:.2f}) 상승 {u}표 → 롱"
    elif near_lo and dn >= min_votes:
        res["d"] = -1
        res["why"] = f"신저가 근접(p {p:.2f}/저 {lo:.2f}) 하락 {dn}표 → 인버스"
    else:
        pos = "신고가 근접" if near_hi else ("신저가 근접" if near_lo else "고·저 모두 멀음")
        res["why"] = f"{pos} / 상승 {u}표·하락 {dn}표 - 무신호"
    return res


def _a10b_tick_impl(kis) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 A10b 신호를 계산하고 매매한다.
    각 평가 시각은 하루 한 번만 처리하고(a10b_state.json에 기록 - 재시작해도 중복 주문 없음),
    평가 시각 이후 A10B_SLOT_LAG_SEC 안에 표본이 없으면 그 평가는 건너뛴다."""
    global _a10b_retry_after
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _a10b_load_state(now.date().isoformat())
    cfg = get_strategy_settings()
    interval = cfg.get("a10b_interval_min", A10B_INTERVAL_MIN)       # ⭐ 대시보드에서 5/10/15 선택
    if interval not in A10B_INTERVAL_VALID:
        interval = A10B_INTERVAL_MIN
    due = [s for s in _a10b_slots(interval, _cfg_first_eval(cfg, "a10b", A10B_FIRST_EVAL)) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():      # ⭐ 2026-10-17: 거래정지 의심 중에는 평가·주문 보류(재개 후 처리)
        return
    if time.time() < _a10b_retry_after:
        return
    name = STRATEGY_NAME[A10B_KEY]
    today_str = now.date().isoformat()
    # 평가 시각을 한참 지난 것(재시작/장중 모드 전환 등)은 한 번에 모두 건너뛴다.
    stale = [s for s in due if _halt_late_sec(s, now_sec) > A10B_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _a10b_mark_done(s_, "missed", save=False)
        _a10b_mark_done(stale[-1], "missed")        # 마지막 한 번만 저장
        logger.warning(f"[{name}] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > A10B_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > A10B_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _a10b_mark_done(slot, "no_sample")
        return      # 아직 표본이 안 쌓였으면 다음 틱에 다시

    # 평가 표본의 ETF 가격으로 평가손익용 최근 가격을 갱신
    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    sig = _a10b_signal(points, eval_ts, tol=cfg.get("a10b_tol", A10B_TOL), interval_min=interval,
                       min_votes=cfg.get("a10b_min_votes", A10B_MIN_VOTES), open_shift_sec=_open_shift_sec(today_str))
    tag = f"[{name}] I={interval}분 {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if sig["late_open"] and today_str not in _a10b_alerted:
        _a10b_alerted.add(today_str)
        logger.warning(f"[{name}] 오늘 첫 유효 표본이 09:01 이후(시초 누락) - 누적은 첫 점 기준으로 리베이스, 신호 신뢰도 낮음")
        notify_alert("warning", f"{name}: 시초 표본 누락일(첫 점 09:01 이후) - 신호 신뢰도 낮음")
    if sig["late_open"] and A10B_HOLD_ON_LATE_OPEN:
        logger.info(f"{tag} 시초 누락일 - 신호 보류")
        _a10b_mark_done(slot, "late_open_hold")
        return
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning("a10b_gap", f"{name}: {sig['why']}")
        _a10b_mark_done(slot, "gap_hold")
        return
    if sig["d"] is not None:
        logger.info(f"{tag} 신호 {sig['why']} (Δ개인 {_fmt_amt(sig['dp'])}, Δ외인 {_fmt_amt(sig['df'])}, Δ기관 {_fmt_amt(sig['do'])})")
    else:
        logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    d = sig["d"]
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A10B_KEY)
    if d is None or d == cur_dir:
        if d is not None:
            logger.info(f"{tag} 같은 방향 신호 - 포지션 유지")
        _a10b_mark_done(slot, f"hold:{d}")
        return

    # 여기부터는 주문이 필요한 경우(신규 진입 또는 반대 전환)
    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _a10b_mark_done(slot, f"trading_off:{d}")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _a10b_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > A10B_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _a10b_mark_done(slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션/손익을 다시 판정한다
    # (정산에서 방금 체결 확정된 수량을 모르고 같은 방향으로 한 번 더 진입하는 것을 막는다).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A10B_KEY)
    if d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _a10b_mark_done(slot, f"hold:{d}")
        return

    allow_entry = True
    if _loss_limit_a10b() > 0:
        pnl = _strategy_pnl(ledger, A10B_KEY)
        if pnl <= -_loss_limit_a10b():
            allow_entry = False
            logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_a10b():,}원 - 신규 진입 중지(청산만 허용)")
            _set_warning("loss:" + A10B_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            if (today_str, A10B_KEY) not in _loss_alerted:
                _loss_alerted.add((today_str, A10B_KEY))
                notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")

    # ⭐ write-ahead: 주문을 내기 "전에" 이 슬롯을 처리중으로 기록한다. 체결 대기 중 프로세스가 죽어 재시작되면
    # 같은 슬롯을 다시 처리해 중복 진입하는 것을 막는다(원장 대조는 계좌>원장을 못 잡는다).
    _a10b_mark_done(slot, "in_progress")
    result = f"trade:{d}"
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산")
        if not _b8b_close(kis, _mx(A10B_KEY, cur_dir), "반대신호청산", key=A10B_KEY):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _a10b_mark_done(slot, "close_unconfirmed")
            _push_strategy_summary()
            return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, A10B_KEY)}주 진입")
        if not _b8b_open(kis, d, "진입", key=A10B_KEY):
            result = "open_failed"
    else:
        result = "entry_blocked_loss_limit"
    _a10b_mark_done(slot, result)
    _push_strategy_summary()


def _a10b_tick(kis) -> None:
    """A10b 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("a10b_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), A10B_KEY):
        return
    with _virtual_ctx(virt):
        _a10b_tick_impl(kis)


_a10b_err_ts = 0.0


def _a10b_tick_guarded(kis) -> None:
    """A10b 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    global _a10b_err_ts
    if time.time() - _a10b_err_ts < 30:
        return
    try:
        _a10b_tick(kis)
    except Exception as e:
        _a10b_err_ts = time.time()
        logger.error(f"[A10b] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"A10b 처리 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-18 신규: S4 유사도 최고(60/30/0.50, 개인반전, H11컷) (정의는 상단 S4_* 상수 주석 참조)
# A10b와 같은 뼈대: 1분 표본 이력에서 읽고, 신호 계산(_s4_signal)은 순수 함수, 주문은 _b8b_open/_b8b_close(key=S4_KEY) 재사용.
# ---------------------------------------------------------------
S4_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "s4_state.json")
_s4_state = {"date": None, "done": {}}     # done: {"HH:MM:SS": 결과 요약} - 이미 처리한 평가 시각(재시작해도 중복 주문 방지)
_s4_retry_after = 0.0
_s4_alerted = set()


def _s4_slots(interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초 단위, 자정 기준): 첫 평가(기본 S4_FIRST_EVAL)부터 interval_min분마다, H11 한도(S4_LAST_ENTRY) 이하까지."""
    interval_min = S4_INTERVAL_MIN if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or S4_FIRST_EVAL) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(S4_LAST_ENTRY), max(int(interval_min), 1) * 60
    while t < last:      # 백테스트 H11(_time_cutoff)은 t >= 14:30:00 에서 신규 진입/전환을 막는다 → 14:30:00 슬롯 제외
        slots.append(t)
        t += step
    return slots


def _s4_load_state(today_str: str) -> dict:
    global _s4_state
    if _s4_state.get("date") == today_str:
        return _s4_state
    st = {"date": today_str, "done": {}}
    try:
        if os.path.exists(S4_STATE_FILE):
            with open(S4_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[S4] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"S4 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[S4] 상태 복원 실패(빈 상태로 시작): {e}")
    _s4_state = st
    return st


def _s4_mark_done(slot_sec: int, result: str, save: bool = True) -> None:
    _s4_state["done"][_b8b_hms(slot_sec)] = result
    if not save:
        return
    try:
        _atomic_write_json(S4_STATE_FILE, _s4_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[S4] 상태 저장 실패(무시): {e}")


def _s4_signal(points: list, t_sec: int, interval_min: int = None, window_min: int = None,
               threshold: float = None, gap_hold_sec: int = None, open_shift_sec: int = 0, personal_rev: bool = True) -> dict:
    """평가 시각 t_sec(자정 기준 초, 반드시 표본 시각)의 S4 신호를 계산한다.
    반환 dict: d(+1 롱 / -1 인버스 / None 무신호), why, leader(personal_rev/foreign/institution), conc(주체별 일치율·유효분수),
    delta(리더의 I분 누적 변화, 개인은 반전 후), late_open, gap.
    분 단위 처리: 분 안의 마지막 표본 값, 표본 없는 분은 직전 값(첫 표본 이전은 첫 표본 값). 지수/누적 모두 같은 방식.
    일치율: 최근 W분의 1분 변화 중 지수·주체 둘 다 변화가 있는 분만 세고, 부호가 같으면 일치. 개인은 누적 부호를 뒤집어 계산."""
    interval_min = S4_INTERVAL_MIN if interval_min is None else interval_min
    window_min = S4_WINDOW_MIN if window_min is None else window_min
    threshold = S4_THRESHOLD if threshold is None else threshold
    gap_hold_sec = S4_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "why": "", "leader": None, "conc": {}, "delta": None, "late_open": False, "gap": False}
    pts = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if 9 * 3600 <= ts <= t_sec:
            pts.append((ts, pt))
    pts.sort(key=lambda x: x[0])
    valid = [(ts, pt) for ts, pt in pts if pt.get("idx") is not None and not pt.get("stale_idx")]
    if not valid:
        res["why"] = "유효한 지수 표본 없음"
        return res
    if valid[-1][0] != t_sec:
        res["why"] = "평가 시각 표본에 지수 값이 없음"
        return res
    first_ts = valid[0][0]
    res["late_open"] = first_ts > _secs("09:01:00") + int(open_shift_sec)
    lb_sec = t_sec - max(int(interval_min), int(window_min)) * 60
    if gap_hold_sec and gap_hold_sec > 0:
        for (a, _), (b, _) in zip(valid, valid[1:]):
            if b >= lb_sec and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res

    def make_series(src, field):
        # 세 주체가 모두 0인 미발표 표본은 제외(기존 유사도 계산과 동일)
        out = []
        for ts, pt in src:
            if ts < first_ts or pt.get(field) is None:
                continue
            if field in ("prsn", "frgn", "orgn") and pt.get("prsn") == 0 and pt.get("frgn") == 0 and pt.get("orgn") == 0:
                continue
            out.append((ts, float(pt[field])))
        return out

    def val_at_min(series, minute: int):
        if not series:
            return None
        lim = (minute + 1) * 60
        before = [v for ts, v in series if ts < lim]
        return before[-1] if before else series[0][1]

    idx_s = make_series(valid, "idx")
    flow_s = {"prsn": make_series(pts, "prsn"), "frgn": make_series(pts, "frgn"), "orgn": make_series(pts, "orgn")}
    cur_min = t_sec // 60
    cands = ((("personal_rev", "prsn", -1) if personal_rev else ("personal", "prsn", 1)),      # ⭐ 2026-10-25: personal_rev=False 면 개인을 뒤집지 않는다(리포트 #41)
             ("foreign", "frgn", 1), ("institution", "orgn", 1))   # 동률 우선순위 순서
    best_key, best_ratio, best_sgn, best_field = None, None, 1, None
    for key, field, sgn in cands:
        match = steps = 0
        for m in range(cur_min - int(window_min) + 1, cur_min + 1):
            i1, i0 = val_at_min(idx_s, m), val_at_min(idx_s, m - 1)
            v1, v0 = val_at_min(flow_s[field], m), val_at_min(flow_s[field], m - 1)
            if None in (i1, i0, v1, v0):
                continue
            di, dv = i1 - i0, (v1 - v0) * sgn
            if di != 0 and dv != 0:
                steps += 1
                if (di > 0) == (dv > 0):
                    match += 1
        ratio = (match / steps) if steps > 0 else None
        res["conc"][key] = (None if ratio is None else round(ratio, 3), steps)
        if ratio is not None and (best_ratio is None or ratio > best_ratio):
            best_key, best_ratio, best_sgn, best_field = key, ratio, sgn, field
    if best_key is None:
        res["why"] = "일치율 계산 불가(유효 분 없음) - 무신호"
        return res
    conc_txt = " / ".join(f"{k} {('-' if v[0] is None else f'{v[0]*100:.0f}%')}({v[1]}분)" for k, v in res["conc"].items())
    if best_ratio < threshold:
        res["why"] = f"최고 일치율 {best_ratio*100:.0f}% < 기준 {threshold*100:.0f}% ({conc_txt}) - 무신호"
        return res
    v1, v0 = val_at_min(flow_s[best_field], cur_min), val_at_min(flow_s[best_field], cur_min - int(interval_min))
    if v1 is None or v0 is None:
        res["why"] = f"리더 {best_key} 누적 변화 계산 불가 - 무신호"
        return res
    delta = (v1 - v0) * best_sgn
    res.update({"leader": best_key, "delta": delta})
    if delta > 0:
        res["d"] = 1
        res["why"] = f"리더 {best_key}({best_ratio*100:.0f}%) I분 누적 증가 → 롱 [{conc_txt}]"
    elif delta < 0:
        res["d"] = -1
        res["why"] = f"리더 {best_key}({best_ratio*100:.0f}%) I분 누적 감소 → 인버스 [{conc_txt}]"
    else:
        res["why"] = f"리더 {best_key}({best_ratio*100:.0f}%) I분 누적 변화 0 - 무신호 [{conc_txt}]"
    return res


def _s4_tick_impl(kis) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 S4 신호를 계산하고 매매한다.
    각 평가 시각은 하루 한 번만 처리하고(s4_state.json에 기록), 평가 시각 이후 S4_SLOT_LAG_SEC 안에 표본이 없으면 건너뛴다."""
    global _s4_retry_after
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _s4_load_state(now.date().isoformat())
    cfg = get_strategy_settings()
    s4_interval = cfg.get("s4_interval_min", S4_INTERVAL_MIN)
    due = [s for s in _s4_slots(s4_interval, _cfg_first_eval(cfg, "s4", S4_FIRST_EVAL)) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():
        return
    if time.time() < _s4_retry_after:
        return
    name = STRATEGY_NAME[S4_KEY]
    today_str = now.date().isoformat()
    stale = [s for s in due if _halt_late_sec(s, now_sec) > S4_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _s4_mark_done(s_, "missed", save=False)
        _s4_mark_done(stale[-1], "missed")
        logger.warning(f"[{name}] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > S4_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > S4_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _s4_mark_done(slot, "no_sample")
        return

    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    sig = _s4_signal(points, eval_ts, interval_min=s4_interval,
                     window_min=cfg.get("s4_window_min", S4_WINDOW_MIN),
                     threshold=cfg.get("s4_threshold", S4_THRESHOLD), open_shift_sec=_open_shift_sec(today_str))
    tag = f"[{name}] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if sig["late_open"] and today_str not in _s4_alerted:
        _s4_alerted.add(today_str)
        logger.warning(f"[{name}] 오늘 첫 유효 표본이 09:01 이후(시초 누락) - 누적은 첫 점 기준으로 리베이스, 신호 신뢰도 낮음")
        notify_alert("warning", f"{name}: 시초 표본 누락일(첫 점 09:01 이후) - 신호 신뢰도 낮음")
    if sig["late_open"] and S4_HOLD_ON_LATE_OPEN:
        logger.info(f"{tag} 시초 누락일 - 신호 보류")
        _s4_mark_done(slot, "late_open_hold")
        return
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning("s4_gap", f"{name}: {sig['why']}")
        _s4_mark_done(slot, "gap_hold")
        return
    logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    d = sig["d"]
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, S4_KEY)
    if d is None or d == cur_dir:
        if d is not None:
            logger.info(f"{tag} 같은 방향 신호 - 포지션 유지")
        _s4_mark_done(slot, f"hold:{d}")
        return

    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _s4_mark_done(slot, f"trading_off:{d}")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _s4_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > S4_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _s4_mark_done(slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션/손익을 다시 판정한다
    # (정산에서 방금 체결 확정된 수량을 모르고 같은 방향으로 한 번 더 진입하는 것을 막는다).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, S4_KEY)
    if d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _s4_mark_done(slot, f"hold:{d}")
        return

    allow_entry = True
    if _loss_limit_s4() > 0:
        pnl = _strategy_pnl(ledger, S4_KEY)
        if pnl <= -_loss_limit_s4():
            allow_entry = False
            logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_s4():,}원 - 신규 진입 중지(청산만 허용)")
            _set_warning("loss:" + S4_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            if (today_str, S4_KEY) not in _loss_alerted:
                _loss_alerted.add((today_str, S4_KEY))
                notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")

    # write-ahead: 주문 전에 슬롯을 처리중으로 기록(체결 대기 중 프로세스가 죽어도 중복 진입 방지)
    _s4_mark_done(slot, "in_progress")
    result = f"trade:{d}"
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산")
        if not _b8b_close(kis, _mx(S4_KEY, cur_dir), "반대신호청산", key=S4_KEY):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _s4_mark_done(slot, "close_unconfirmed")
            _push_strategy_summary()
            return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, S4_KEY)}주 진입")
        if not _b8b_open(kis, d, "진입", key=S4_KEY):
            result = "open_failed"
    else:
        result = "entry_blocked_loss_limit"
    _s4_mark_done(slot, result)
    _push_strategy_summary()


def _s4_tick(kis) -> None:
    """S4 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("s4_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), S4_KEY):
        return
    with _virtual_ctx(virt):
        _s4_tick_impl(kis)


_s4_err_ts = 0.0


def _s4_tick_guarded(kis) -> None:
    """S4 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    global _s4_err_ts
    if time.time() - _s4_err_ts < 30:
        return
    try:
        _s4_tick(kis)
    except Exception as e:
        _s4_err_ts = time.time()
        logger.error(f"[S4] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"S4 처리 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-21 신규: A8 가격중립 3주체 합성 + H10 손절. S4와 같은 뼈대(1분 표본 이력, 평가 시각 하루 1회 처리, 전용 원장 A8_KEY, _b8b_open/_b8b_close 재사용).
# ---------------------------------------------------------------
A8_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "a8_state.json")
_a8_state = {"date": None, "done": {}, "blk": 0}     # done: {"HH:MM:SS": 결과} / blk: H10 재진입 금지 방향(+1 롱, -1 인버스, 0 없음)
_a8_retry_after = 0.0
_a8_alerted = set()
_a8_beta_cache = {"key": None, "beta": None}


# ---------------------------------------------------------------
# A8 순수 계산(주문/파일 접근 없음) - 백테스트(daily_backtest_v5_44.py)의 make_grid / _beta_table / A8 / _stop_guard 와 같은 정의.
# ---------------------------------------------------------------
def _a8_grid(points: list, upto_sec: int = None):
    """백테스트 make_grid 와 같은 1분 격자. 09:00부터 1분 간격, 각 분 시각 이하의 마지막 표본 값(첫 표본 이전은 첫 표본 값, 값이 없으면 앞 값).
    반환: {"p","f","o","x"} 각각 길이 n 의 리스트(개인/외국인/기관 누적, 지수) 또는 None.
    지수는 0 이하/없음이면 앞 값으로 채우고 앞쪽 결측은 첫 유효값으로 채운다(백테스트 _ffill_col 과 동일).
    upto_sec 를 주면 그 시각 이하 표본만 쓰고 격자를 그 시각의 분까지 만든다(오늘 판단용). None 이면 마지막 표본의 분까지(지난 날짜 β 추정용)."""
    rows = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
            pr, fr, og = pt.get("prsn"), pt.get("frgn"), pt.get("orgn")
            if pr is None or fr is None or og is None:
                continue
            ix = pt.get("idx")
            ix = float(ix) if ix is not None and float(ix) > 0 else None
            if A8_GRID_SKIP_STALE and pt.get("stale_idx"):
                ix = None                               # 전일값 그대로/비율 이탈 지수 표본은 격자 지수에서 제외(앞 값·첫 유효값으로 채움)
            rows.append((ts, float(pr), float(fr), float(og), ix))
        except Exception:
            continue
    if upto_sec is not None:
        rows = [r for r in rows if r[0] <= upto_sec]
    rows = [r for r in rows if r[0] >= 9 * 3600]
    if not rows:
        return None
    rows.sort(key=lambda r: r[0])
    xs, last = [], None
    for r in rows:
        if r[4] is not None:
            last = r[4]
        xs.append(last)
    first_valid = next((v for v in xs if v is not None), None)
    if first_valid is None:
        return None
    xs = [first_valid if v is None else v for v in xs]
    end_ts = int(upto_sec) if upto_sec is not None else rows[-1][0]
    n = int((end_ts - 9 * 3600) // 60) + 1
    if n <= 0:
        return None
    ts_list = [r[0] for r in rows]
    g = {"p": [], "f": [], "o": [], "x": []}
    j = 0
    for i in range(n):
        t = 9 * 3600 + i * 60
        while j + 1 < len(ts_list) and ts_list[j + 1] <= t:
            j += 1
        g["p"].append(rows[j][1]); g["f"].append(rows[j][2]); g["o"].append(rows[j][3]); g["x"].append(xs[j])
    return g


def _a8_beta(prior_grids: list, interval_min: int) -> dict:
    """백테스트 _beta_table: 지난 날짜들의 (주체 I분 증감) = β × (지수 I분 증감) 원점 회귀 기울기. 표본 m 은 max(I,30)분부터.
    지난 날짜가 없거나 분모가 0이면 해당 주체는 None(신호 없음)."""
    out = {}
    for c in ("p", "f", "o"):
        sxy = sxx = 0.0
        cnt = 0
        for g in prior_grids:
            if not g:
                continue
            for m in range(max(int(interval_min), 30), len(g["x"])):
                x = g["x"][m] - g["x"][m - interval_min]
                y = g[c][m] - g[c][m - interval_min]
                sxy += x * y
                sxx += x * x
                cnt += 1
        out[c] = (sxy / sxx) if (cnt > 0 and sxx > 0) else (0.0 if cnt > 0 else None)
    return out


def _a8_signal(points: list, t_sec: int, beta: dict, interval_min: int = None, gap_hold_sec: int = None, p_sign: int = -1) -> dict:
    """평가 시각 t_sec 의 A8 신호. 점수 = -개인e + 외국인e + 기관e,  e = (주체 I분 증감) - β × (지수 I분 증감). 점수>0 롱(+1), <0 인버스(-1), 0/계산불가 None.
    반환: d, why, score, e(주체별), gap."""
    interval_min = A8_INTERVAL_MIN if interval_min is None else int(interval_min)
    gap_hold_sec = A8_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "why": "", "score": None, "e": {}, "gap": False}
    if not beta or any(beta.get(k) is None for k in ("p", "f", "o")):
        res["why"] = "지난 날짜 이력이 없어 β 를 추정할 수 없음 - 무신호"
        return res
    if gap_hold_sec and gap_hold_sec > 0:
        lb = t_sec - interval_min * 60
        tss = []
        for pt in points or []:
            try:
                ts = _secs(pt["t"])
            except Exception:
                continue
            if 9 * 3600 <= ts <= t_sec and pt.get("idx") is not None:
                tss.append(ts)
        tss.sort()
        for a, b in zip(tss, tss[1:]):
            if b >= lb and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res
    g = _a8_grid(points, upto_sec=t_sec)
    if g is None:
        res["why"] = "유효한 표본 없음"
        return res
    m = int((t_sec - 9 * 3600) // 60)
    m = min(m, len(g["x"]) - 1)
    m0 = max(m - interval_min, 0)
    di = g["x"][m] - g["x"][m0]
    e = {c: (g[c][m] - g[c][m0]) - beta[c] * di for c in ("p", "f", "o")}
    score = p_sign * e["p"] + e["f"] + e["o"]      # p_sign=-1: A8 / +1: 개인반전(개인 부호를 뒤집은 데이터의 e 는 -e 이므로 +개인e)
    res.update({"score": score, "e": e})
    txt = f"점수 {score:,.0f} = {'-' if p_sign < 0 else '+'}개인 {e['p']:,.0f} + 외국인 {e['f']:,.0f} + 기관 {e['o']:,.0f} (지수 {interval_min}분 증감 {di:+.2f})"
    if score > 0:
        res["d"] = 1
        res["why"] = f"{txt} → 롱"
    elif score < 0:
        res["d"] = -1
        res["why"] = f"{txt} → 인버스"
    else:
        res["why"] = f"{txt} → 0 - 무신호"
    return res


def _a8_stop_hit(entry_px: float, cur_px: float, stop_pct: float = None) -> bool:
    """H10: 보유 ETF(롱=KODEX200, 인버스=KODEX 인버스 모두 매수 포지션)가 진입가 대비 stop_pct% 이상 손실이면 True."""
    stop_pct = A8_STOP_PCT if stop_pct is None else stop_pct
    if not entry_px or entry_px <= 0 or not cur_px or cur_px <= 0:
        return False
    return (cur_px / entry_px - 1.0) <= -stop_pct / 100.0


def _a8_slots(interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초 단위, 자정 기준): 첫 평가(기본 A8_FIRST_EVAL)부터 interval_min분마다 A8_LAST_EVAL 이하까지."""
    interval_min = A8_INTERVAL_MIN if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or A8_FIRST_EVAL) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(A8_LAST_EVAL), max(int(interval_min), 1) * 60
    while t <= last:
        slots.append(t)
        t += step
    return slots


def _a8_h10_step(cur_dir: int, entry_px, cur_px, d, blk: int, stop_pct: float = None):
    """H10 상태 전이(백테스트 _stop_guard 와 같은 순서). 반환 (act, 새 blk):
    "flat" = 손절(청산만, 같은 방향 재진입 금지 시작) / "blocked" = 재진입 금지 중이라 이번 신호 무시 / "signal" = 일반 신호 처리."""
    if cur_dir != 0 and _a8_stop_hit(entry_px, cur_px, stop_pct):
        return "flat", cur_dir
    if blk:
        if d == blk:
            return "blocked", blk
        blk = 0
    return "signal", blk


def _a8_prior_days(today_str: str) -> list:
    """오늘 이전 날짜 이력 파일의 날짜 목록(오름차순)."""
    base = DAY_DIR
    out = set()
    try:
        for name in os.listdir(base):
            if name.startswith(INTRADAY_SIMILARITY_HISTORY_PREFIX) and name.endswith((".json", ".jsonl")):
                ds = name[len(INTRADAY_SIMILARITY_HISTORY_PREFIX):].rsplit(".json", 1)[0]
                if len(ds) == 10 and ds < today_str:
                    out.add(ds)
    except Exception as e:
        logger.warning(f"[A8] 이력 폴더 읽기 실패: {e}")
    return sorted(out)


def _a8_get_beta(today_str: str, interval_min: int) -> dict:
    """오늘 이전 모든 날짜로 추정한 β(주체별). 하루 한 번(날짜·간격·이력 파일 수가 바뀔 때만) 다시 계산한다."""
    days = _a8_prior_days(today_str)
    key = (today_str, int(interval_min), tuple(days))
    if _a8_beta_cache["key"] == key and _a8_beta_cache["beta"] is not None:
        return _a8_beta_cache["beta"]
    grids = []
    for ds in days:
        try:
            pts = _load_similarity_history(ds).get("points") or []
            g = _a8_grid(pts)
            if g is not None and len(g["x"]) >= 30:      # 백테스트 load_days: 표본 30개 미만인 날은 제외
                grids.append(g)
        except Exception as e:
            logger.warning(f"[A8] {ds} 이력 읽기 실패(β 추정에서 제외): {e}")
    beta = _a8_beta(grids, int(interval_min))
    _a8_beta_cache["key"], _a8_beta_cache["beta"] = key, beta
    logger.info(f"[A8] β 추정(I={int(interval_min)}분, 지난 {len(grids)}일): " +
                (" / ".join(f"{n} {beta[k]:.2f}" for n, k in (("개인", "p"), ("외국인", "f"), ("기관", "o"))) if beta.get("p") is not None else "이력 없음 - 오늘은 무신호"))
    return beta


def _a8_load_state(today_str: str) -> dict:
    global _a8_state
    if _a8_state.get("date") == today_str:
        return _a8_state
    st = {"date": today_str, "done": {}, "blk": 0}
    try:
        if os.path.exists(A8_STATE_FILE):
            with open(A8_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                st["blk"] = int(raw.get("blk") or 0) if raw.get("blk") in (-1, 0, 1) else 0
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[A8] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"A8 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[A8] 상태 복원 실패(빈 상태로 시작): {e}")
    _a8_state = st
    return st


def _a8_save_state() -> None:
    try:
        _atomic_write_json(A8_STATE_FILE, _a8_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[A8] 상태 저장 실패(무시): {e}")


def _a8_mark_done(slot_sec: int, result: str, save: bool = True) -> None:
    _a8_state["done"][_b8b_hms(slot_sec)] = result
    if save:
        _a8_save_state()


def _a8_entry_px(ledger: dict, d: int):
    """원장에 기록된 A8 보유분의 평균 매수가(수수료 제외). 없으면 None."""
    pos = ledger["strategies"][A8_KEY]["kospi200" if d > 0 else "inverse"]
    if pos["qty"] > 0 and pos["cost"] > 0:
        return pos["cost"] / pos["qty"] / (1 + TRADE_FEE_RATE)
    return None


def _a8_cur_px(points: list, slot_sec: int, d: int):
    """평가 시각 이하의 마지막 ETF 가격(롱=KODEX200, 인버스=인버스). 없으면 최근 조회가."""
    field = "k200" if d > 0 else "inv"
    best = None
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        v = pt.get(field)
        if v and ts <= slot_sec and (best is None or ts >= best[0]):
            best = (ts, float(v))
    if best:
        return best[1]
    v = _last_prices.get("kospi200" if d > 0 else "inverse")
    return float(v) if v else None


def _a8_tick_impl(kis) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 A8 신호를 계산하고 H10 규칙으로 매매한다.
    각 평가 시각은 하루 한 번만 처리하고(a8_state.json), 평가 시각 이후 A8_SLOT_LAG_SEC 안에 표본이 없으면 건너뛴다."""
    global _a8_retry_after
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _a8_load_state(now.date().isoformat())
    cfg = get_strategy_settings()
    a8_interval = int(cfg.get("a8_interval_min", A8_INTERVAL_MIN) or A8_INTERVAL_MIN)
    due = [s for s in _a8_slots(a8_interval, _cfg_first_eval(cfg, "a8", A8_FIRST_EVAL)) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():
        return
    if time.time() < _a8_retry_after:
        return
    name = STRATEGY_NAME[A8_KEY]
    today_str = now.date().isoformat()
    stale = [s for s in due if _halt_late_sec(s, now_sec) > A8_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _a8_mark_done(s_, "missed", save=False)
        _a8_mark_done(stale[-1], "missed")
        logger.warning(f"[{name}] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > A8_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > A8_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _a8_mark_done(slot, "no_sample")
        return

    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    # 신호는 평가 시각(slot) 이하 표본으로 계산한다(백테스트와 같은 시점). eval_ts 표본은 "슬롯 시각까지 데이터가 도착했다"는 확인용.
    beta = _a8_get_beta(today_str, a8_interval)
    sig = _a8_signal(points, slot, beta, interval_min=a8_interval)
    tag = f"[{name}] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning("a8_gap", f"{name}: {sig['why']}")
        _a8_mark_done(slot, "gap_hold")
        return
    logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    d = sig["d"]
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A8_KEY)

    # H10: 손절 확인 → 재진입 금지 확인 (백테스트 _stop_guard 와 같은 순서)
    entry_px = _a8_entry_px(ledger, cur_dir) if cur_dir != 0 else None
    cur_px = _a8_cur_px(points, slot, cur_dir) if cur_dir != 0 else None
    act, new_blk = _a8_h10_step(cur_dir, entry_px, cur_px, d, int(state.get("blk") or 0), (cfg.get("a8_stop_pct") or None))
    if cur_dir != 0 and entry_px is None:
        logger.warning(f"{tag} 원장에 A8 평균 매수가가 없어 손절 판정을 건너뜀(원장 확인 필요)")
    if act == "blocked":
        logger.info(f"{tag} H10 재진입 금지 중({'롱' if state['blk'] > 0 else '인버스'}) - 같은 방향 신호 무시")
        _a8_mark_done(slot, f"blocked:{d}")
        return
    if act == "signal" and new_blk != state.get("blk"):
        state["blk"] = new_blk
        logger.info(f"{tag} H10 재진입 금지 해제(신호가 꺼지거나 반대로 바뀜)")
        _a8_save_state()

    stop_exit = (act == "flat")
    if stop_exit:
        logger.warning(f"{tag} H10 손절: {'KODEX200' if cur_dir > 0 else '인버스'} 진입가 {entry_px:,.0f} → 현재 {cur_px:,.0f} "
                       f"({(cur_px / entry_px - 1) * 100:+.2f}% ≤ -{(cfg.get('a8_stop_pct') or A8_STOP_PCT):.1f}%) - 청산만 하고 재진입 금지")
    else:
        if d is None or d == cur_dir:
            if d is not None:
                logger.info(f"{tag} 같은 방향 신호 - 포지션 유지")
            _a8_mark_done(slot, f"hold:{d}")
            return

    if not stop_exit and not _virt_on() and not get_trading_enabled():      # H10 손절은 중지 중에도 청산
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _a8_mark_done(slot, f"trading_off:{d}")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _a8_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > A8_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _a8_mark_done(slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션을 다시 판정한다(방금 체결 확정된 수량을 모르고 중복 진입하는 것 방지).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A8_KEY)
    if stop_exit and cur_dir == 0:
        logger.info(f"{tag} 정산 후 보유 없음 - 손절 청산 불필요")
        _a8_mark_done(slot, "stop_nopos")
        return
    if not stop_exit and d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _a8_mark_done(slot, f"hold:{d}")
        return

    allow_entry = True
    if not stop_exit and _loss_limit_a8() > 0:
        pnl = _strategy_pnl(ledger, A8_KEY)
        if pnl <= -_loss_limit_a8():
            allow_entry = False
            logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_a8():,}원 - 신규 진입 중지(청산만 허용)")
            _set_warning("loss:" + A8_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            if (today_str, A8_KEY) not in _loss_alerted:
                _loss_alerted.add((today_str, A8_KEY))
                notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")

    # write-ahead: 주문 전에 슬롯을 처리중으로 기록(체결 대기 중 프로세스가 죽어도 중복 진입 방지)
    _a8_mark_done(slot, "in_progress")
    if stop_exit:
        state["blk"] = cur_dir              # 같은 방향 재진입 금지(주문 전에 기록 - 늦은 체결 대비)
        _a8_save_state()
        if _b8b_close(kis, _mx(A8_KEY, cur_dir), "H10손절", key=A8_KEY):
            _a8_mark_done(slot, f"stop:{cur_dir}")
        else:
            logger.warning(f"{tag} 손절 청산 체결 미확인 - 다음 평가에서 다시 판정")
            _a8_mark_done(slot, "close_unconfirmed")
        _push_strategy_summary()
        return
    result = f"trade:{d}"
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산")
        if not _b8b_close(kis, _mx(A8_KEY, cur_dir), "반대신호청산", key=A8_KEY):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _a8_mark_done(slot, "close_unconfirmed")
            _push_strategy_summary()
            return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, A8_KEY)}주 진입")
        if not _b8b_open(kis, d, "진입", key=A8_KEY):
            result = "open_failed"
    else:
        result = "entry_blocked_loss_limit"
    _a8_mark_done(slot, result)
    _push_strategy_summary()


def _a8_tick(kis) -> None:
    """A8 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("a8_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), A8_KEY):
        return
    with _virtual_ctx(virt):
        _a8_tick_impl(kis)


_a8_err_ts = 0.0


def _a8_tick_guarded(kis) -> None:
    """A8 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    global _a8_err_ts
    if time.time() - _a8_err_ts < 30:
        return
    try:
        _a8_tick(kis)
    except Exception as e:
        _a8_err_ts = time.time()
        logger.error(f"[A8] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"A8 처리 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-12-09 신규: 조합4개 실매매 엔진 (1.개외기/수급·2.개반외기/수급·3.개반/수급·14 4개 레그, 레그별 전용 원장 s15a~s15d).
#   A8 과 같은 뼈대: 1분 표본 이력 → 평가 시각(t=30,60,...)마다 하루 한 번 처리(s15_state.json, 재시작해도 중복 주문 없음) → _b8b_open/_b8b_close 로 주문.
#   레그별 최소보유(분)·일 손실한도(3.개반/수급 200bp, 매 틱 감시)는 strategy15.py 의 allowed_change / loss_hit 를 그대로 쓴다(백테스트와 같은 판정).
# ---------------------------------------------------------------
S15_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "s15_state.json")
_s15_state = {"date": None, "done": {}, "t0": None, "legs": {}, "blend": None}
_s15_retry_after = 0.0
_s15_stop_retry_after = 0.0


def _s15_load_state(today_str: str) -> dict:
    global _s15_state
    if _s15_state.get("date") == today_str:
        return _s15_state
    st = {"date": today_str, "done": {}, "t0": None, "legs": {}, "blend": None}
    try:
        if os.path.exists(S15_STATE_FILE):
            with open(S15_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                st["t0"] = int(raw["t0"]) if isinstance(raw.get("t0"), (int, float)) else None
                if isinstance(raw.get("legs"), dict):
                    st["legs"] = {k: v for k, v in raw["legs"].items() if k in S15_LEG_KEYS and isinstance(v, dict)}
                if isinstance(raw.get("blend"), dict) and "on" in raw["blend"]:
                    st["blend"] = raw["blend"]                    # ⭐ 2026-12-12: 옵션 ① 당일 판정(하루 한 번 고정)
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[조합4개] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"조합4개 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[조합4개] 상태 복원 실패(빈 상태로 시작): {e}")
    _s15_state = st
    return st


def _s15_save_state() -> None:
    try:
        _atomic_write_json(S15_STATE_FILE, _s15_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[조합4개] 상태 저장 실패(무시): {e}")


def _s15_mark_done(slot_sec: int, result: str, save: bool = True) -> None:
    _s15_state["done"][_b8b_hms(slot_sec)] = result
    if save:
        _s15_save_state()


def _s15_leg(leg: str) -> dict:
    return _s15_state["legs"].setdefault(leg, {"entry_t": None, "dir": 0, "entry_px": None, "realized": 0.0, "halted": False})


def _s15_start_offset():
    """⭐ 2026-12-09: 대시보드 조합4개 시작시각(strategy_params.s15.start_time, "HH:MM") → 첫 평가 분 인덱스(09:30 = 30).
    미지정이면 None(기본 t=30). 형식이 틀리거나 09:01~15:00 밖이면 무시하고 기본값."""
    try:
        raw = ((get_strategy_settings().get("strategy_params") or {}).get(S15_SUM_KEY) or {}).get("start_time")
        if not raw:
            return None
        m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", str(raw))
        off = int(m.group(1)) * 60 + int(m.group(2)) - 9 * 60 if m else None
        if off is not None and 1 <= off <= S15.EVAL_LAST:
            return off
        logger.debug(f"[조합4개] 시작시각 {raw!r} 무시(09:01~15:00) - 기본값 사용")
    except Exception as e:
        logger.debug(f"[조합4개] 시작시각 조회 실패 - 기본값 사용: {e}")
    return None


def _s15_slots(t0: int, start_off=None) -> list:
    """평가 시각(초): 분 인덱스 t=첫 평가, +30, ... ≤360 → 09:00 + (t0 + t)분. 첫 평가는 start_off(없으면 30). S15_LAST_EVAL_SEC(15:19) 이하만."""
    out = []
    for t in range(S15.EVAL_FIRST if start_off is None else start_off, S15.EVAL_LAST + 1, S15.EVAL_STEP):
        s = 9 * 3600 + (t0 + t) * 60
        if s <= S15_LAST_EVAL_SEC:
            out.append(s)
    return out


def _s15_build(points: list, upto_sec: int):
    """1분 이력 → 조합4개 격자. 분 인덱스 t=0 은 09:00 이후 첫 표본의 분(명세 1장), 각 분은 그 분 시작 시각 이하의 마지막 표본(룩어헤드 없음).
    지수/ETF 가격이 0 이하/없음이면 앞 값으로 채우고 앞쪽 결측은 첫 유효값으로 채운다. 반환: {"g": {"p","f","o","x"}, "k": [...], "v": [...], "t0", "n"} 또는 None."""
    rows = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
            pr, fr, og = pt.get("prsn"), pt.get("frgn"), pt.get("orgn")
            if pr is None or fr is None or og is None:
                continue
            def _pos(v):
                try:
                    f = float(v)
                    return f if f > 0 else None
                except (TypeError, ValueError):
                    return None
            rows.append((ts, float(pr), float(fr), float(og), _pos(pt.get("idx")), _pos(pt.get("k200")), _pos(pt.get("inv"))))
        except Exception:
            continue
    rows = [r for r in rows if 9 * 3600 <= r[0] <= upto_sec]
    if not rows:
        return None
    rows.sort(key=lambda r: r[0])

    def _fill(col):
        out, last = [], None
        for r in rows:
            if r[col] is not None:
                last = r[col]
            out.append(last)
        first = next((v for v in out if v is not None), None)
        return None if first is None else [first if v is None else v for v in out]
    xs, ks, vs = _fill(4), _fill(5), _fill(6)
    if xs is None:
        return None
    t0 = int((rows[0][0] - 9 * 3600) // 60)
    n = int((upto_sec - 9 * 3600) // 60) - t0 + 1
    if n <= 0:
        return None
    g = {"p": [], "f": [], "o": [], "x": []}
    k_l, v_l = [], []
    ts_list = [r[0] for r in rows]
    j = 0
    for i in range(n):
        tt = 9 * 3600 + (t0 + i) * 60
        while j + 1 < len(ts_list) and ts_list[j + 1] <= tt:
            j += 1
        g["p"].append(rows[j][1]); g["f"].append(rows[j][2]); g["o"].append(rows[j][3]); g["x"].append(xs[j])
        k_l.append(ks[j] if ks else None); v_l.append(vs[j] if vs else None)
    g["k"], g["t0"] = k_l, t0          # s15d(A1) 신호용
    return {"g": g, "k": k_l, "v": v_l, "t0": t0, "n": n}


def _s15_entry_px(ledger: dict, key: str, d: int):
    pos = ledger["strategies"][key]["kospi200" if d > 0 else "inverse"]
    if pos["qty"] > 0 and pos["cost"] > 0:
        return pos["cost"] / pos["qty"] / (1 + TRADE_FEE_RATE)
    return None


def _s15_px(bd: dict, d: int, i: int):
    arr = bd["k"] if d > 0 else bd["v"]
    return arr[i] if 0 <= i < len(arr) else None


def _s15_sync_leg(ledger: dict, leg: str) -> int:
    """원장의 실제 보유와 엔진 상태를 맞춘다(익절/위험관리/수동 청산으로 포지션이 사라진 경우 진입 정보를 지운다). 현재 논리 방향 반환."""
    cur = _b8b_position_dir(ledger, leg)
    ls = _s15_leg(leg)
    if cur == 0 and ls.get("entry_t") is not None:
        out_px = ls.pop("out_px", None)                  # 늦게 체결된 신호청산 손익 반영
        if out_px and ls.get("entry_px"):
            ls["realized"] = float(ls.get("realized") or 0.0) + float(out_px) / float(ls["entry_px"]) - 1.0 - S15_COST_FRAC
        ls["entry_t"], ls["dir"], ls["entry_px"] = None, 0, None
        _s15_save_state()
    elif cur != 0:
        if ls.get("entry_t") is None and ls.get("order_t") is not None and ls.get("order_dir") == cur:
            px = _s15_entry_px(ledger, leg, _mx(leg, cur))   # 늦게 체결된 매수: 진입가·진입시각 복원
            if px:
                ls["entry_t"], ls["entry_px"] = ls.pop("order_t"), float(px)
                ls.pop("order_dir", None)
                ls["realized"] = float(ls.get("realized") or 0.0) - S15_COST_FRAC
                ls["dir"] = cur
                _s15_save_state()
        if (ls.get("dir") or 0) != cur:
            ls["dir"] = cur                              # 재시작 등으로 방향 기록이 없으면 원장 기준으로 채운다
    return cur


def _s15_loss_scan(kis) -> None:
    """3.개반/수급 레그(s15c)의 일 손실한도(200bp): 보유 중이면 매 틱, 진입 다음 분부터 현재 분까지 평가손익(실현+평가) <= -한도 인지 본다.
    발동하면 즉시 청산하고 그날 그 레그는 재진입하지 않는다(명세 2장). 청산이 미확인이면 10초 뒤 다시 시도한다."""
    global _s15_stop_retry_after
    leg = "s15c"
    limit = S15.LEG_SPECS[leg]["loss_bp"]
    ls = _s15_state["legs"].get(leg)
    if limit <= 0 or not ls or (ls.get("halted") and not ls.get("stop_pending")):
        return
    if ls.get("entry_t") is None and ls.get("order_t") is not None:
        _s15_sync_leg(_load_strategy_ledger(), leg)
    if ls.get("entry_t") is None or not ls.get("entry_px"):
        return
    if time.time() < _s15_stop_retry_after:
        return
    now = datetime.now(KST)
    now_sec = _secs(now.strftime("%H:%M:%S"))
    t0 = _s15_state.get("t0")
    if t0 is None or now_sec >= _secs(INTRADAY_FINAL_SELL_TIME + ":00"):
        return                                           # 15:25 이후는 공통 전량청산이 처리
    points = _load_similarity_history(now.date().isoformat()).get("points") or []
    bd = _s15_build(points, now_sec)
    if not bd or bd["t0"] != t0:
        return
    d = int(ls.get("dir") or 0)
    if d == 0:
        return
    hit_i = None
    for i in range(int(ls["entry_t"]) + 1, bd["n"]):
        p = _s15_px(bd, _mx(leg, d), i)           # 거울매매면 실제 보유 ETF 가격으로 판정
        if p and S15.loss_hit(float(ls["entry_px"]), float(p), float(ls.get("realized") or 0.0), limit):
            hit_i = i
            break
    if hit_i is None:
        return
    ledger = _load_strategy_ledger()      # 3.개반/수급 손절은 '매매 중지' 중에도 동작한다
    cur = _s15_sync_leg(ledger, leg)
    if cur == 0:
        return
    name = STRATEGY_NAME[leg]
    p_hit = _s15_px(bd, _mx(leg, d), hit_i)
    ls["halted"], ls["stop_pending"] = True, True      # 주문 전에 재진입 금지(청산은 확인될 때까지 재시도)
    _s15_save_state()
    logger.warning(f"[{name}] 일 손실한도 {limit}bp 도달({'KODEX200' if d > 0 else '인버스'} 진입가 {float(ls['entry_px']):,.0f} → {float(p_hit):,.0f}) - 청산하고 오늘 재진입 안 함")
    if _b8b_close(kis, _mx(leg, cur), "손실한도", key=leg):
        ls["realized"] = float(ls.get("realized") or 0.0) + float(p_hit) / float(ls["entry_px"]) - 1.0 - S15_COST_FRAC
        ls["entry_t"], ls["dir"], ls["entry_px"], ls["stop_pending"] = None, 0, None, False
        _s15_save_state()
        _set_warning("s15_stop", f"{name} 일 손실한도 {limit}bp 발동 - 오늘 재진입 없음")
        _push_strategy_summary()
    else:
        _s15_stop_retry_after = time.time() + 10
        logger.warning(f"[{name}] 손실한도 청산 체결 미확인 - 10초 뒤 다시 시도")


def _s15_tick_impl(kis) -> None:
    """메인 루프(1~2초)에서 호출. ① 3.개반/수급 레그 손실한도 감시 ② 평가 시각이 되면 1분 이력으로 4개 레그 신호를 계산해 레그별로 매매한다."""
    global _s15_retry_after
    if not S15_AVAILABLE:
        return
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    today_str = now.date().isoformat()
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _s15_load_state(today_str)
    _s15_loss_scan(kis)

    t0 = state.get("t0")
    if t0 is None:
        _so = _s15_start_offset()           # 대시보드 시작시각이 09:30보다 이르면 t0 도 그 시각부터 잡는다(안 그러면 첫 평가들이 missed 처리됨)
        if now_sec < 9 * 3600 + 60 * (S15.EVAL_FIRST if _so is None else min(_so, S15.EVAL_FIRST)):
            return
        pts0 = _load_similarity_history(today_str).get("points") or []
        first = [ _secs(p["t"]) for p in pts0 if p.get("t") and _secs(p["t"]) >= 9 * 3600 ]
        if not first:
            return
        t0 = int((min(first) - 9 * 3600) // 60)
        state["t0"] = t0
        _s15_save_state()
        if t0 > 0:
            logger.warning(f"[조합4개] 오늘 첫 데이터 {_b8b_hms(9 * 3600 + t0 * 60)} - 분 인덱스 t=0 을 그 시각으로 잡아 평가 시각이 {t0}분 뒤로 밀림(명세 1장)")
    due = [s for s in _s15_slots(t0, _s15_start_offset()) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():
        return
    if time.time() < _s15_retry_after:
        return
    stale = [s for s in due if _halt_late_sec(s, now_sec) > S15_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _s15_mark_done(s_, "missed", save=False)
        _s15_mark_done(stale[-1], "missed")
        logger.warning(f"[조합4개] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > S15_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > S15_SLOT_LAG_SEC:
            logger.warning(f"[조합4개] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _s15_mark_done(slot, "no_sample")
        return
    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    bd = _s15_build(points, slot)          # 평가 시각 이하 표본만(룩어헤드 없음)
    tag = f"[조합4개] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if not bd or bd["t0"] != t0:
        logger.warning(f"{tag} 격자를 만들 수 없거나 t=0 이 바뀜(첫 표본 변화) - 이번 평가 건너뜀")
        _s15_mark_done(slot, "bad_grid")
        return
    t = (slot - 9 * 3600) // 60 - t0
    sigs = {}
    for leg in S15.LEG_KEYS:
        try:
            sigs[leg] = S15.leg_signal(leg, bd["g"], t)
        except Exception as e:
            logger.error(f"{tag} {S15.LEG_SPECS[leg]['label']} 신호 계산 실패: {e}")
            sigs[leg] = {"tgt": None, "why": f"계산 실패: {e}"}
        logger.info(f"{tag} t={t} {S15.LEG_SPECS[leg]['label']}: {sigs[leg]['why']}")

    # ⭐ 2026-12-12 신규: 선택 옵션 ①+②(기본 꺼짐). ① 은 하루 한 번 고정한 판정, ② 는 평가 시각마다 설정을 읽는다.
    _blend = _s15_blend_decision(today_str)
    _leg_mult = S15_LEG_WEIGHT * ((1.0 - float(_blend.get("w") or 0.5)) if _blend.get("on") else 1.0)
    try:
        _n = int(_safe_trade_qty_desc(1))
        if _n % 4 and not _blend.get("on"):
            logger.warning(f"[조합4개] 고정수량 {_n}주는 4의 배수가 아님 → 레그당 {max(1, _n // 4)}주, 합계 {max(1, _n // 4) * 4}주(백테스트 4등분과 다름)")
    except Exception:
        pass
    _opts = (get_strategy_settings().get("s15_opts") or S15_OPTS_DEFAULT)
    _chase_bp = float(_opts.get("chase_bp") or 100) if _opts.get("chase") else 0.0
    _chase_logged = set()

    def _plan(ledger):
        plan = {}
        for leg in S15.LEG_KEYS:
            ls = _s15_leg(leg)
            cur = _s15_sync_leg(ledger, leg)
            tgt = sigs[leg]["tgt"]
            _bp = _chase_bp or (100.0 if _adopted_chase(leg) else 0.0)
            if _bp > 0 and tgt is not None:
                _t2 = _s15_chase_adjust(tgt, cur, bd["g"]["x"], t, _bp)
                if _t2 != tgt and leg not in _chase_logged:
                    _chase_logged.add(leg)
                    logger.info(f"{tag} {S15.LEG_SPECS[leg]['label']}: 추격금지(옵션②) - 시가 대비 +{_bp:g}bp 이상, KODEX200 신규 매수 차단(목표 0)")
                tgt = _t2
            if ls.get("halted") or tgt is None:
                plan[leg] = ("skip", cur, tgt)
            elif S15.allowed_change(cur, tgt, t, ls.get("entry_t") if cur != 0 else None, S15.LEG_SPECS[leg]["min_hold"]):
                plan[leg] = ("change", cur, tgt)
            else:
                plan[leg] = ("hold", cur, tgt)
        return plan

    plan = _plan(_load_strategy_ledger())
    if not any(v[0] == "change" for v in plan.values()):
        for leg, (act, cur, tgt) in plan.items():
            if act == "hold" and tgt != cur:
                logger.info(f"{tag} {S15.LEG_SPECS[leg]['label']}: 최소보유 {S15.LEG_SPECS[leg]['min_hold']}분 미충족 - 포지션 유지")
        _s15_mark_done(slot, "hold")
        return
    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _s15_mark_done(slot, "trading_off")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _s15_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > S15_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _s15_mark_done(slot, "blocked")
        return
    plan = _plan(_load_strategy_ledger())          # 정산 후 최신 원장으로 다시 판정(중복 진입 방지)

    _s15_mark_done(slot, "in_progress")            # write-ahead: 주문 전에 슬롯을 처리중으로 기록
    results = {}
    for leg in S15.LEG_KEYS:
        act, cur, tgt = plan[leg]
        if act != "change":
            results[leg] = act
            continue
        name = STRATEGY_NAME[leg]
        ls = _s15_leg(leg)
        if cur != 0:
            logger.info(f"{tag} {name}: {'KODEX200' if cur > 0 else '인버스'} 청산(목표 {'KODEX200' if tgt > 0 else ('인버스' if tgt < 0 else '무포지션')})")
            ls["out_px"] = _s15_px(bd, _mx(leg, cur), bd["n"] - 1)
            _s15_save_state()
            if not _b8b_close(kis, _mx(leg, cur), "신호청산", key=leg):
                logger.warning(f"{tag} {name}: 청산 체결 미확인 - 새 진입은 하지 않음(다음 평가에서 재판단)")
                results[leg] = "close_unconfirmed"
                continue
            p_out = _s15_px(bd, _mx(leg, cur), bd["n"] - 1)
            if p_out and ls.get("entry_px"):
                ls["realized"] = float(ls.get("realized") or 0.0) + float(p_out) / float(ls["entry_px"]) - 1.0 - S15_COST_FRAC
            ls["entry_t"], ls["dir"], ls["entry_px"] = None, 0, None
            ls.pop("out_px", None)
        if tgt != 0:
            logger.info(f"{tag} {name}: {'KODEX200' if tgt > 0 else '인버스'} 진입(고정수량 × {_leg_mult:g}{' · 옵션① 혼합일' if _blend.get('on') else ''})")
            ls["order_t"], ls["order_dir"] = t, tgt
            _s15_save_state()
            if _b8b_open(kis, tgt, "진입", key=leg, qty_mult=_leg_mult):
                ls.pop("order_t", None)
                ls.pop("order_dir", None)
                px_in = _s15_entry_px(_load_strategy_ledger(), leg, _mx(leg, tgt)) or _s15_px(bd, _mx(leg, tgt), bd["n"] - 1)
                ls["entry_t"], ls["dir"], ls["entry_px"] = t, tgt, (float(px_in) if px_in else None)
                ls["realized"] = float(ls.get("realized") or 0.0) - S15_COST_FRAC
                results[leg] = f"trade:{tgt}"
            else:
                results[leg] = "open_failed"
        else:
            results[leg] = "flat"
    _s15_mark_done(slot, "done:" + ",".join(f"{k[-1]}={v}" for k, v in results.items()))
    _push_strategy_summary()


def _s15_tick(kis) -> None:
    """조합4개 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("s15_enabled")
    if virt:
        _led = _load_strategy_ledger()
        if any(_has_real_activity(_led, k) for k in S15_LEG_KEYS):
            return
    with _virtual_ctx(virt):
        _s15_tick_impl(kis)


_s15_err_ts = 0.0


def _s15_tick_guarded(kis) -> None:
    """조합4개 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 반복되지 않게 30초 쉰다."""
    global _s15_err_ts
    if time.time() - _s15_err_ts < 30:
        return
    try:
        _s15_tick(kis)
    except Exception as e:
        _s15_err_ts = time.time()
        logger.error(f"[조합4개] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"조합4개 처리 실패: {e}")


_s15_tick_guarded.live_flag = "s15_enabled"


# ---------------------------------------------------------------
# ⭐ 2026-12-12 신규: (1) 조합4개 선택 옵션 ①+② 보조 함수  (2) A 모멘텀 전환 실매매 엔진(amom / 옵션 ① 의 A참조 레그 s15m 공용)
#   (1) 옵션은 settings.s15_opts 로만 켠다(기본 꺼짐). 꺼져 있으면 조합4개 동작은 종전과 완전히 같다.
#   (2) A 엔진은 S15/A8 과 같은 뼈대: 1분 표본 이력 → 체크 시각마다 처리(amom_state.json, 재시작해도 중복 주문 없음) → _b8b_open/_b8b_close 로 주문.
#       신호 계산은 strategy_amom.py(백테스트와 같은 함수). 체결은 체크 시각 직후 시장가, 마감 청산은 시스템 공통 15:25(백테스트는 15:30).
# ---------------------------------------------------------------
def _s15_chase_adjust(tgt, cur: int, xs: list, t: int, bp: float):
    """옵션 ② 추격금지(매수만, 백테스트 v10 §5-2 / 전략15 문서 7-7 `long`): 평가 시각 t 의 시가 대비 지수 등락 ≥ bp 이고 신호가 KODEX200(+1)이면
    신규 매수를 차단해 목표를 0 으로 한다. 이미 KODEX200 을 보유 중(cur=+1)이면 차단하지 않고 그대로 둔다. 인버스(-1)/무포지션/None 신호는 건드리지 않는다."""
    if tgt != 1 or cur == 1 or bp <= 0:
        return tgt
    try:
        x0, xt = float(xs[0]), float(xs[t])
    except (TypeError, ValueError, IndexError):
        return tgt
    if x0 > 0 and (xt / x0 - 1.0) * 10000.0 >= bp - 1e-9:
        return 0
    return tgt


def _s15_blend_decision(today_str: str) -> dict:
    """옵션 ①(전일 B 일손익 < 0 → 당일 A2 w + B (1-w)) 의 당일 판정. 하루 한 번 계산해 s15_state.json 에 고정한다(장중에 설정을 바꿔도 그날은 그대로).
    전일 B = s15a~s15d 일별 통계 pnl 합(직전 거래일). 기록이 없으면 혼합하지 않는다. 반환 {"on","w","opt","prev","prev_pnl"}."""
    st = _s15_load_state(today_str)
    b = st.get("blend")
    if isinstance(b, dict) and "on" in b:
        return b
    opts = (get_strategy_settings().get("s15_opts") or S15_OPTS_DEFAULT)
    w = float(opts.get("a_blend_w") or 0.5)
    prev, pnl, on = None, None, False
    if opts.get("a_blend") and AM_AVAILABLE:
        try:
            prev = _rest_prev_trading_date(date.fromisoformat(today_str))
            with _daily_stats_lock:
                rec = (_load_daily_stats().get(prev) or {}) if prev else {}
                legs = [rec[k] for k in S15_B_LEG_KEYS if isinstance(rec.get(k), dict)]
            if legs:
                pnl = sum(float(x.get("pnl", 0) or 0) for x in legs)
                on = pnl < 0
        except Exception as e:
            logger.warning(f"[조합4개] 옵션① 전일 B 손익 조회 실패 - 오늘은 혼합하지 않음: {e}")
    b = {"on": bool(on), "w": w, "opt": bool(opts.get("a_blend")), "prev": prev, "prev_pnl": pnl}
    st["blend"] = b
    _s15_save_state()
    if b["opt"]:
        if on:
            logger.info(f"[조합4개] 옵션① 혼합일 - 전일({prev}) B 손익 {pnl:+,.0f} < 0 → 오늘 A2 {w:.0%} + B {1 - w:.0%}")
            _fq = _safe_trade_qty_desc(1)
            try:
                if int(_fq) * S15_LEG_WEIGHT * (1.0 - w) < 1:
                    logger.warning(f"[조합4개] 옵션① 고정수량 {_fq}주가 작아 B 레그 수량이 줄지 않음(레그당 1주 하한) - A 몫만 추가됨. 고정수량 {int(round(1 / (S15_LEG_WEIGHT * (1.0 - w))))}주 이상에서 비율이 맞습니다")
            except Exception:
                pass
        else:
            logger.info(f"[조합4개] 옵션① 오늘은 혼합 안 함 - 전일({prev}) B 손익 {'기록 없음' if pnl is None else format(pnl, '+,.0f')}")
    return b


def _am_load_state(today_str: str) -> dict:
    global _am_state
    if _am_state.get("date") == today_str:
        return _am_state
    st = {"date": today_str, "p": {}}
    try:
        if os.path.exists(AMOM_STATE_FILE):
            with open(AMOM_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("p"), dict):
                for k, v in raw["p"].items():
                    if k in (AMOM_KEY, S15M_KEY) and isinstance(v, dict) and isinstance(v.get("done"), dict):
                        st["p"][k] = v
                        _stuck = [h for h, r in v["done"].items() if r == "in_progress"]
                        if _stuck:
                            logger.error(f"[A전략] {STRATEGY_NAME[k]} 이전 실행이 주문 처리 중 중단된 체크 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                            notify_alert("error", f"{STRATEGY_NAME[k]} 체크 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[A전략] 상태 복원 실패(빈 상태로 시작): {e}")
    _am_state = st
    return st


def _am_save_state() -> None:
    try:
        _atomic_write_json(AMOM_STATE_FILE, _am_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[A전략] 상태 저장 실패(무시): {e}")


def _am_ps(key: str) -> dict:
    return _am_state["p"].setdefault(key, {"done": {}, "first_min": None, "base": None, "pc": None})


def _am_mark(ps: dict, slot_sec: int, result: str, save: bool = True) -> None:
    ps["done"][_b8b_hms(slot_sec)] = result
    if save:
        _am_save_state()


def _am_run(kis, key: str, p: dict, qty_mult: float) -> None:
    """A 모멘텀 전환 1회 처리(메인 루프에서 매 틱 호출 - 체크 시각이 아니면 즉시 반환). key = AMOM_KEY(단독) / S15M_KEY(옵션① 혼합 레그)."""
    if not AM_AVAILABLE:
        return
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    today_str = now.date().isoformat()
    now_sec = _secs(now.strftime("%H:%M:%S"))
    _am_load_state(today_str)
    ps = _am_ps(key)
    t0_sec = 9 * 3600 + AM.hhmm_to_min(p["t0"]) * 60
    if ps["first_min"] is None:
        if now_sec < t0_sec:
            return
        pts0 = _load_similarity_history(today_str).get("points") or []
        first = [_secs(pt["t"]) for pt in pts0 if pt.get("t") and _secs(pt["t"]) >= 9 * 3600 and pt.get("idx")]
        if not first:
            return
        ps["first_min"] = int((min(first) - 9 * 3600) // 60)
        _am_save_state()
    checks = [9 * 3600 + m * 60 for m in AM.check_minutes(ps["first_min"], p["t0"], p["interval"]) if 9 * 3600 + m * 60 <= AMOM_LAST_EVAL_SEC]
    due = [s for s in checks if s <= now_sec and _b8b_hms(s) not in ps["done"]]
    if not due or ps.get("no_base"):
        return
    if _market_halted():
        return
    if time.time() < _am_retry_after.get(key, 0.0):
        return
    slot = due[-1]                                   # 늦은 이전 체크는 최신 체크가 대신한다(모멘텀은 기준가 대비 상태값이라 경로에 의존하지 않음)
    if len(due) > 1:
        for s_ in due[:-1]:
            _am_mark(ps, s_, "skipped", save=False)
    name = STRATEGY_NAME[key]
    tag = f"[{name}] {_b8b_hms(slot)}"
    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > AMOM_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > AMOM_SLOT_LAG_SEC:
            logger.warning(f"{tag} 평가용 표본이 없음(공백) - 이번 체크 건너뜀")
            _am_mark(ps, slot, "no_sample")
        return
    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])
    bd = _s15_build(points, slot)                    # 체크 시각 이하 표본만(룩어헤드 없음)
    if not bd:
        logger.warning(f"{tag} 격자를 만들 수 없음 - 이번 체크 건너뜀")
        _am_mark(ps, slot, "bad_grid")
        return
    i_now = bd["n"] - 1
    if ps["base"] is None:                           # 기준가 = T0 이후 첫 체크 분의 KODEX200(재시작해도 이력에서 다시 구한다)
        i0 = max(0, (checks[0] - 9 * 3600) // 60 - bd["t0"])
        base = bd["k"][i0] if i0 < bd["n"] else None
        if not base:
            logger.warning(f"{tag} 기준시각 KODEX200 가격 없음 - 오늘 A 전략은 거래하지 않음(백테스트 결측 처리와 같음)")
            ps["no_base"] = True
            _am_mark(ps, slot, "no_base")
            return
        ps["base"] = float(base)
        _am_save_state()
    if ps["pc"] is None:                             # 전일종가 = 직전 자료일의 마지막 유효 지수(없으면 당일 첫 지수 - 백테스트 첫날 규칙)
        pp = _sim_prev_day_last_point(today_str)
        pc = (pp or {}).get("idx")
        ps["pc"] = float(pc) if pc else float(bd["g"]["x"][0])
        _am_save_state()
    ledger = _load_strategy_ledger()
    cur = _b8b_position_dir(ledger, key)
    tgt = AM.target_at(bd["k"][i_now], ps["base"], bd["g"]["x"][i_now], ps["pc"], cur, p["k"], p["idx_filter"])
    if (key == AMOM_KEY and get_strategy_settings().get("amom_chase", True) and p == AMOM_PARAMS_DEFAULT   # 시험한 기본 파라미터일 때만
            and _amom_chase_adopted()):     # 지수가 시가 대비 +1% 이상이면 KODEX200 신규 매수 차단(재현과 같은 함수)
        tgt = _s15_chase_adjust(tgt, cur, bd["g"]["x"], i_now, 100.0)
    if key == S15M_KEY and _adopted_chase(key):
        tgt = _s15_chase_adjust(tgt, cur, bd["g"]["x"], i_now, 100.0)
    mom = (float(bd["k"][i_now]) / ps["base"] - 1.0) * 100.0 if bd["k"][i_now] else float("nan")
    logger.info(f"{tag} 모멘텀 {mom:+.3f}% (K {p['k']:g}%) 지수 {bd['g']['x'][i_now]:,.2f}/전일 {ps['pc']:,.2f} 필터 {'ON' if p['idx_filter'] else 'OFF'} → 목표 "
                f"{'없음' if tgt is None else ('KODEX200' if tgt > 0 else ('인버스' if tgt < 0 else '무포지션'))} (현재 {'KODEX200' if cur > 0 else ('인버스' if cur < 0 else '무포지션')})")
    if tgt is None or tgt == cur:
        _am_mark(ps, slot, "hold")
        return
    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _am_mark(ps, slot, "trading_off")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _am_retry_after[key] = time.time() + 10
        if _halt_late_sec(slot, now_sec) > AMOM_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 체크 건너뜀")
            _am_mark(ps, slot, "blocked")
        return
    cur = _b8b_position_dir(_load_strategy_ledger(), key)          # 정산 후 최신 원장으로 다시 판정(중복 진입 방지)
    if tgt == cur:
        _am_mark(ps, slot, "hold")
        return
    _am_mark(ps, slot, "in_progress")                              # write-ahead: 주문 전에 체크를 처리중으로 기록
    result = "done"
    if cur != 0:
        logger.info(f"{tag} {'KODEX200' if cur > 0 else '인버스'} 청산(목표 {'KODEX200' if tgt > 0 else ('인버스' if tgt < 0 else '무포지션')})")
        if not _b8b_close(kis, _mx(key, cur), "신호청산", key=key):
            logger.warning(f"{tag} 청산 체결 미확인 - 새 진입은 하지 않음(다음 체크에서 재판단)")
            result = "close_unconfirmed"
    if result == "done":
        if tgt != 0:
            logger.info(f"{tag} {'KODEX200' if tgt > 0 else '인버스'} 진입(고정수량 × {qty_mult:g})")
            result = f"trade:{tgt}" if _b8b_open(kis, tgt, "진입", key=key, qty_mult=qty_mult) else "open_failed"
        else:
            result = "flat"
    _am_mark(ps, slot, result)
    _push_strategy_summary()


def _am_tick(kis) -> None:
    """A 전략 단독(amom). 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    cfg = get_strategy_settings()
    virt = not cfg.get("amom_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), AMOM_KEY):
        return
    with _virtual_ctx(virt):
        _am_run(kis, AMOM_KEY, _sanitize_amom_params(cfg.get("amom_params")), 1.0)


def _s15m_tick(kis) -> None:
    """조합4개 옵션 ① 의 A참조 레그(s15m). 당일 판정이 '혼합일'일 때만 A2 를 w 비중으로 매매한다(켜짐=실매매, 꺼짐=가상)."""
    if not (S15_AVAILABLE and AM_AVAILABLE):
        return
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    p = _sanitize_amom_params(AMOM_PARAMS_DEFAULT)                     # 옵션 ① 은 A2 고정(사전 고정 정의, 설정값과 무관)
    if _secs(now.strftime("%H:%M:%S")) < 9 * 3600 + AM.hhmm_to_min(p["t0"]) * 60:
        return
    b = _s15_blend_decision(now.date().isoformat())
    if not b.get("on"):
        return
    virt = not get_strategy_settings().get("s15_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), S15M_KEY):
        return
    with _virtual_ctx(virt):
        _am_run(kis, S15M_KEY, p, float(b.get("w") or 0.5))


AMOM_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "amom_state.json")
_am_state = {"date": None, "p": {}}
_am_retry_after = {}
_am_err_ts = {}


def _make_am_guard(fn, label: str, flag: str):
    def _guarded(kis) -> None:
        if time.time() - _am_err_ts.get(label, 0.0) < 30:
            return
        try:
            fn(kis)
        except Exception as e:
            _am_err_ts[label] = time.time()
            logger.error(f"[{label}] 처리 실패(다른 전략에는 영향 없음): {e}")
            notify_alert("error", f"{label} 처리 실패: {e}")
    _guarded.live_flag = flag
    return _guarded


_am_tick_guarded = _make_am_guard(_am_tick, "A전략", "amom_enabled")
_s15m_tick_guarded = _make_am_guard(_s15m_tick, "조합4개 옵션①", "s15_enabled")
_am_tick_guarded.__name__ = "_am_tick_guarded"
_s15m_tick_guarded.__name__ = "_s15m_tick_guarded"


# ---------------------------------------------------------------
# ⭐ 2026-10-21 신규: A7a 외국인 순수 매매 추종 + 개인반전확인 + H12강도. A8과 같은 뼈대(1분 표본 이력, 평가 시각 하루 1회 처리,
#   전용 원장 A7A_KEY, _b8b_open/_b8b_close 재사용). A8 의 1분 격자/β 함수(_a8_grid/_a8_beta/_a8_prior_days)를 그대로 쓴다. 손절(H10)은 없다.
# ---------------------------------------------------------------
A7A_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "a7a_state.json")
_a7a_state = {"date": None, "done": {}}
_a7a_retry_after = 0.0
_a7a_beta_cache = {"key": None, "val": None}


def _a7a_get_beta(today_str: str, interval_min: int) -> dict:
    """오늘 이전 모든 날짜로 추정한 외국인 β(백테스트 _beta_table 과 같은 정의). 하루 한 번(날짜·간격·이력 수가 바뀔 때만) 다시 계산한다.
    반환 {"f": β 또는 None, "n_days": int}."""
    I = max(int(interval_min), 1)
    days = _a8_prior_days(today_str)
    key = (today_str, I, tuple(days))
    if _a7a_beta_cache["key"] == key and _a7a_beta_cache["val"] is not None:
        return _a7a_beta_cache["val"]
    grids = []
    for ds in days:
        try:
            pts = _load_similarity_history(ds).get("points") or []
            g = _a8_grid(pts)
            if g is not None and len(g["x"]) >= 30:
                grids.append(g)
        except Exception as e:
            logger.warning(f"[A7a] {ds} 이력 읽기 실패(β 추정에서 제외): {e}")
    beta = _a8_beta(grids, I)
    val = {"f": beta.get("f"), "n_days": len(grids)}
    _a7a_beta_cache["key"], _a7a_beta_cache["val"] = key, val
    logger.info(f"[A7a] β 추정(I={I}분, 지난 {len(grids)}일): " + (f"외국인 β {val['f']:.2f}" if val["f"] is not None else "이력 없음 - 오늘은 무신호"))
    return val


def _a7a_zd(g: dict, m: int, interval_min: int) -> float:
    """백테스트 zd(g, 3, m, I, L=90, minn=15): 당일 분 격자에서 I분 지수 증감 시계열(최근 L분)의 마지막 값 z-점수. 표본 부족/분산 0 이면 0."""
    lo = max(interval_min, m - A7A_Z_WINDOW)
    if m + 1 - lo < A7A_Z_MIN_N:
        return 0.0
    v = [g["x"][i] - g["x"][i - interval_min] for i in range(lo, m + 1)]
    mean = sum(v) / len(v)
    s = math.sqrt(sum((x - mean) ** 2 for x in v) / len(v))
    return float((v[-1] - mean) / s) if s > 0 else 0.0


def _a7a_signal(points: list, t_sec: int, beta: dict, interval_min: int = None, gap_hold_sec: int = None) -> dict:
    """평가 시각 t_sec 의 A7a 신호(순수 계산 - 주문/파일 접근 없음).
    1) 외국인 순수 움직임 e = 외국인 I분 증감 - β × 지수 I분 증감 → 방향 d0(+1 롱 / -1 인버스, 0 이면 무신호)
    2) 개인반전확인: 개인 I분 증감이 d0 와 반대 부호일 때만 d = d0. 같은 방향이거나 0 이면 무신호
    3) H12강도: d 가 지수 I분 증감 방향과 같고 |zd| >= A7A_BOOST_Z 이면 mult = A7A_BOOST_MULT, 아니면 1(백테스트 _strength_mult 와 동일)
    반환: d, mult, why, gap, e, dp, di, z"""
    interval_min = A7A_INTERVAL_MIN if interval_min is None else int(interval_min)
    gap_hold_sec = A7A_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "mult": 1, "why": "", "gap": False, "e": None, "dp": None, "di": None, "z": None}
    if not beta or beta.get("f") is None:
        res["why"] = "지난 날짜 이력이 없어 β 를 추정할 수 없음 - 무신호"
        return res
    if gap_hold_sec and gap_hold_sec > 0:
        lb = t_sec - interval_min * 60
        tss = []
        for pt in points or []:
            try:
                ts = _secs(pt["t"])
            except Exception:
                continue
            if 9 * 3600 <= ts <= t_sec and pt.get("idx") is not None:
                tss.append(ts)
        tss.sort()
        for a, b in zip(tss, tss[1:]):
            if b >= lb and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res
    g = _a8_grid(points, upto_sec=t_sec)
    if g is None:
        res["why"] = "유효한 표본 없음"
        return res
    mm = min(int((t_sec - 9 * 3600) // 60), len(g["x"]) - 1)
    m0 = max(mm - interval_min, 0)
    di = g["x"][mm] - g["x"][m0]
    dp = g["p"][mm] - g["p"][m0]
    ef = (g["f"][mm] - g["f"][m0]) - beta["f"] * di
    res.update({"e": ef, "dp": dp, "di": di})
    txt = f"외국인 순수 {ef:,.0f} (지수 {interval_min}분 증감 {di:+.2f}), 개인 {dp:+,.0f}"
    if ef == 0:
        res["why"] = f"{txt} → 순수 움직임 0 - 무신호"
        return res
    d0 = 1 if ef > 0 else -1
    if dp == 0 or (dp > 0) == (d0 > 0):
        res["why"] = f"{txt} → 개인이 같은 방향/변화 없음(개인반전확인 불충족) - 무신호"
        return res
    z = _a7a_zd(g, mm, interval_min)
    res["z"] = z
    mult = A7A_BOOST_MULT if (di != 0 and (di > 0) == (d0 > 0) and abs(z) >= A7A_BOOST_Z) else 1
    res["d"], res["mult"] = d0, mult
    res["why"] = (f"{txt} → {'롱' if d0 > 0 else '인버스'}" +
                  (f", 지수 z {z:+.2f}" if z is not None else "") + (f" ≥ {A7A_BOOST_Z:g} 강도 x{mult}" if mult > 1 else ""))
    return res


def _a7a_slots(interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초): 첫 평가(기본 A7A_FIRST_EVAL)부터 interval_min분마다 A7A_LAST_EVAL 이하까지."""
    interval_min = A7A_INTERVAL_MIN if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or A7A_FIRST_EVAL) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(A7A_LAST_EVAL), max(int(interval_min), 1) * 60
    while t <= last:
        slots.append(t)
        t += step
    return slots


def _a7a_load_state(today_str: str) -> dict:
    global _a7a_state
    if _a7a_state.get("date") == today_str:
        return _a7a_state
    st = {"date": today_str, "done": {}}
    try:
        if os.path.exists(A7A_STATE_FILE):
            with open(A7A_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[A7a] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"A7a 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[A7a] 상태 복원 실패(빈 상태로 시작): {e}")
    _a7a_state = st
    return st


def _a7a_save_state() -> None:
    try:
        _atomic_write_json(A7A_STATE_FILE, _a7a_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[A7a] 상태 저장 실패(무시): {e}")


def _a7a_mark_done(slot_sec: int, result: str, save: bool = True) -> None:
    _a7a_state["done"][_b8b_hms(slot_sec)] = result
    if save:
        _a7a_save_state()


def _a7a_tick_impl(kis) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 A7a 신호를 계산하고 매매한다.
    각 평가 시각은 하루 한 번만 처리하고(a7a_state.json), 평가 시각 이후 A7A_SLOT_LAG_SEC 안에 표본이 없으면 건너뛴다."""
    global _a7a_retry_after
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    state = _a7a_load_state(now.date().isoformat())
    cfg = get_strategy_settings()
    interval = int(cfg.get("a7a_interval_min", A7A_INTERVAL_MIN) or A7A_INTERVAL_MIN)
    due = [s for s in _a7a_slots(interval, _cfg_first_eval(cfg, "a7a", A7A_FIRST_EVAL)) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():
        return
    if time.time() < _a7a_retry_after:
        return
    name = STRATEGY_NAME[A7A_KEY]
    today_str = now.date().isoformat()
    stale = [s for s in due if _halt_late_sec(s, now_sec) > A7A_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _a7a_mark_done(s_, "missed", save=False)
        _a7a_mark_done(stale[-1], "missed")
        logger.warning(f"[{name}] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > A7A_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > A7A_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _a7a_mark_done(slot, "no_sample")
        return

    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    beta = _a7a_get_beta(today_str, interval)
    sig = _a7a_signal(points, slot, beta, interval_min=interval)
    tag = f"[{name}] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning("a7a_gap", f"{name}: {sig['why']}")
        _a7a_mark_done(slot, "gap_hold")
        return
    logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    d, mult = sig["d"], int(sig.get("mult") or 1)
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A7A_KEY)
    if d is None or d == cur_dir:
        if d is not None:
            logger.info(f"{tag} 같은 방향 신호 - 포지션 유지(수량 조정 없음)")
        _a7a_mark_done(slot, f"hold:{d}")
        return

    if not _virt_on() and not get_trading_enabled():
        logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
        _a7a_mark_done(slot, f"trading_off:{d}")
        return
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _a7a_retry_after = time.time() + 10
        if _halt_late_sec(slot, now_sec) > A7A_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _a7a_mark_done(slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션을 다시 판정한다(방금 체결 확정된 수량을 모르고 중복 진입하는 것 방지).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, A7A_KEY)
    if d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _a7a_mark_done(slot, f"hold:{d}")
        return

    allow_entry = True
    if _loss_limit_a7a() > 0:
        pnl = _strategy_pnl(ledger, A7A_KEY)
        if pnl <= -_loss_limit_a7a():
            allow_entry = False
            logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_a7a():,}원 - 신규 진입 중지(청산만 허용)")
            _set_warning("loss:" + A7A_KEY, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
            if (today_str, A7A_KEY) not in _loss_alerted:
                _loss_alerted.add((today_str, A7A_KEY))
                notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")

    # write-ahead: 주문 전에 슬롯을 처리중으로 기록(체결 대기 중 프로세스가 죽어도 중복 진입 방지)
    _a7a_mark_done(slot, "in_progress")
    result = f"trade:{d}:x{mult}"
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산")
        if not _b8b_close(kis, _mx(A7A_KEY, cur_dir), "반대신호청산", key=A7A_KEY):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _a7a_mark_done(slot, "close_unconfirmed")
            _push_strategy_summary()
            return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, A7A_KEY)}주 x{mult} 진입")
        if not _b8b_open(kis, d, "진입" if mult == 1 else f"진입x{mult}", key=A7A_KEY, qty_mult=mult):
            result = "open_failed"
    else:
        result = "entry_blocked_loss_limit"
    _a7a_mark_done(slot, result)
    _push_strategy_summary()


def _a7a_tick(kis) -> None:
    """A7a 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get("a7a_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), A7A_KEY):
        return
    with _virtual_ctx(virt):
        _a7a_tick_impl(kis)


_a7a_err_ts = 0.0


def _a7a_tick_guarded(kis) -> None:
    """A7a 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    global _a7a_err_ts
    if time.time() - _a7a_err_ts < 30:
        return
    try:
        _a7a_tick(kis)
    except Exception as e:
        _a7a_err_ts = time.time()
        logger.error(f"[A7a] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"A7a 처리 실패: {e}")


# ---------------------------------------------------------------
# ⭐ 2026-10-24 신규: V "외국인+기관 합 vs 지수 괴리(역추세)" I=10 + 개인반전확인 (H9청산 / H11컷). 정의는 상단 VH9_KEY 주석 참조.
#   A7a 와 같은 뼈대(1분 표본 이력, 평가 시각 하루 1회 처리, 전용 원장, _b8b_open/_b8b_close 재사용). A8 의 1분 격자(_a8_grid)를 그대로 쓰고
#   β 추정은 하지 않는다. 두 변형(vh9/vh11)은 상태 파일·원장·재시도 시각이 서로 독립이다.
# ---------------------------------------------------------------
V_STATE_FILES = {_vk: os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{_vk}_state.json") for _vk in V_VARIANTS}
_v_states = {_vk: {"date": None, "done": {}} for _vk in V_VARIANTS}
_v_retry_after = {_vk: 0.0 for _vk in V_VARIANTS}
_v_err_ts = {_vk: 0.0 for _vk in V_VARIANTS}


def _v_signal(points: list, t_sec: int, interval_min: int = None, gap_hold_sec: int = None) -> dict:
    """평가 시각 t_sec 의 V 신호(순수 계산 - 주문/파일 접근 없음).
    1) flow = 외국인 I분 증감 + 기관 I분 증감, di = 지수 I분 증감. flow 와 di 의 부호가 서로 달라야(괴리) 합니다. 같으면 무신호.
    2) 방향 d0 = flow 의 부호(+1 롱 / -1 인버스).
    3) 개인반전확인: 개인 I분 증감 dp 가 d0 와 반대 부호일 때만 d = d0. 같은 방향이거나 0 이면 무신호.
    반환: d(+1/-1/None), why, gap, flow, dp, di
    """
    interval_min = V_INTERVAL_MIN if interval_min is None else int(interval_min)
    gap_hold_sec = V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec
    res = {"d": None, "why": "", "gap": False, "flow": None, "dp": None, "di": None}
    if gap_hold_sec and gap_hold_sec > 0:
        lb = t_sec - interval_min * 60
        tss = []
        for pt in points or []:
            try:
                ts = _secs(pt["t"])
            except Exception:
                continue
            if 9 * 3600 <= ts <= t_sec and pt.get("idx") is not None:
                tss.append(ts)
        tss.sort()
        for a, b in zip(tss, tss[1:]):
            if b >= lb and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return res
    g = _a8_grid(points, upto_sec=t_sec)
    if g is None:
        res["why"] = "유효한 표본 없음"
        return res
    mm = min(int((t_sec - 9 * 3600) // 60), len(g["x"]) - 1)
    m0 = max(mm - interval_min, 0)
    di = g["x"][mm] - g["x"][m0]
    dp = g["p"][mm] - g["p"][m0]
    flow = (g["f"][mm] - g["f"][m0]) + (g["o"][mm] - g["o"][m0])
    res.update({"flow": flow, "dp": dp, "di": di})
    txt = f"외국인+기관 {flow:+,.0f}, 지수 {interval_min}분 증감 {di:+.2f}, 개인 {dp:+,.0f}"
    if flow == 0 or di == 0:
        res["why"] = f"{txt} → 외+기 합 또는 지수 변화가 0 - 무신호"
        return res
    d0 = 1 if flow > 0 else -1
    if (di > 0) == (d0 > 0):
        res["why"] = f"{txt} → 지수와 같은 방향(괴리 없음) - 무신호"
        return res
    if dp == 0 or (dp > 0) == (d0 > 0):
        res["why"] = f"{txt} → 개인이 같은 방향/변화 없음(개인반전확인 불충족) - 무신호"
        return res
    res["d"] = d0
    res["why"] = f"{txt} → 지수와 괴리·개인 반대 → {'롱' if d0 > 0 else '인버스'}"
    return res


# ---------------------------------------------------------------
# ⭐ 2026-10-24 신규: 나머지 상위 전략 7종의 신호(순수 계산 - 주문/파일 접근 없음). 정의는 상단 S4P_KEY 주석 참조.
# ---------------------------------------------------------------
def _g_gap_and_grid(points: list, t_sec: int, look_min: int, gap_hold_sec: int, res: dict):
    """공통: 표본 공백 검사(최근 look_min분 안 공백이 gap_hold_sec 초과면 보류) + 1분 격자. 반환 (g, mm) 또는 None(res 에 사유)."""
    if gap_hold_sec and gap_hold_sec > 0:
        lb = t_sec - int(look_min) * 60
        tss = []
        for pt in points or []:
            try:
                ts = _secs(pt["t"])
            except Exception:
                continue
            if 9 * 3600 <= ts <= t_sec and pt.get("idx") is not None:
                tss.append(ts)
        tss.sort()
        for a, b in zip(tss, tss[1:]):
            if b >= lb and b - a > gap_hold_sec:
                res["gap"] = True
                res["why"] = f"표본 간격 {b - a}초 공백({_b8b_hms(a)}→{_b8b_hms(b)}) - 신호 보류"
                return None
    g = _a8_grid(points, upto_sec=t_sec)
    if g is None:
        res["why"] = "유효한 표본 없음"
        return None
    return g, min(int((t_sec - 9 * 3600) // 60), len(g["x"]) - 1)


def _g_set_dir(res: dict, val, txt: str, zero_msg: str) -> dict:
    """val 부호 → d(+1 롱 / -1 인버스), 0 이면 무신호."""
    if val > 0:
        res["d"], res["why"] = 1, f"{txt} → 롱"
    elif val < 0:
        res["d"], res["why"] = -1, f"{txt} → 인버스"
    else:
        res["why"] = f"{txt} → {zero_msg} - 무신호"
    return res


def _a2_signal(points: list, t_sec: int, interval_min: int, gap_hold_sec: int = None) -> dict:
    """A2 외국인 가속: (이번 I분 외국인 증감) - (직전 I분 외국인 증감). 직전 구간이 장 시작 전이면 09:00 에서 자른다(m0=max(m-I,0))."""
    res = {"d": None, "mult": 1, "why": "", "gap": False}
    I = max(int(interval_min), 1)
    r = _g_gap_and_grid(points, t_sec, 2 * I, V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    m0, m00 = max(mm - I, 0), max(mm - 2 * I, 0)
    cur, prev = g["f"][mm] - g["f"][m0], g["f"][m0] - g["f"][m00]
    acc = cur - prev
    return _g_set_dir(res, acc, f"외국인 {I}분 증감 이번 {cur:+,.0f} - 직전 {prev:+,.0f} = 가속 {acc:+,.0f}", "가속 0")


def _a4_signal(points: list, t_sec: int, interval_min: int, gap_hold_sec: int = None) -> dict:
    """A4 기타법인(잔차 = -(개인+외국인+기관)) 초과흐름: (최근 I분 증감) - (오늘 누적 ÷ 지난 분 × I). 플러스 롱 / 마이너스 인버스.
    개인반전확인: 같은 I분 개인 증감이 그 방향과 반대일 때만 진입(같은 방향/0 이면 무신호)."""
    res = {"d": None, "mult": 1, "why": "", "gap": False}
    I = max(int(interval_min), 1)
    r = _g_gap_and_grid(points, t_sec, I, V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    if mm <= 0:
        res["why"] = "장 시작 직후(경과 분 0) - 무신호"
        return res
    m0 = max(mm - I, 0)
    ce = lambda m: -(g["p"][m] + g["f"][m] + g["o"][m])
    chg = ce(mm) - ce(m0)
    pace = ce(mm) / mm * I
    ex = chg - pace
    dp = g["p"][mm] - g["p"][m0]
    txt = f"기타법인 {I}분 증감 {chg:+,.0f} - 평균속도 {pace:+,.0f} = 초과 {ex:+,.0f}, 개인 {dp:+,.0f}"
    if ex == 0:
        res["why"] = f"{txt} → 초과분 0 - 무신호"
        return res
    d0 = 1 if ex > 0 else -1
    if dp == 0 or (dp > 0) == (d0 > 0):
        res["why"] = f"{txt} → 개인이 같은 방향/변화 없음(개인반전확인 불충족) - 무신호"
        return res
    res["d"], res["why"] = d0, f"{txt} → 개인 반대 → {'롱' if d0 > 0 else '인버스'}"
    return res


def _a7b_signal(points: list, t_sec: int, beta: dict, interval_min: int, gap_hold_sec: int = None) -> dict:
    """A7b 기관 순수 움직임 추종: e = (기관 I분 증감) - β_기관 × (지수 I분 증감). 플러스 롱 / 마이너스 인버스. 개인반전확인/강도 없음."""
    res = {"d": None, "mult": 1, "why": "", "gap": False}
    if not beta or beta.get("o") is None:
        res["why"] = "지난 날짜 이력이 없어 β 를 추정할 수 없음 - 무신호"
        return res
    I = max(int(interval_min), 1)
    r = _g_gap_and_grid(points, t_sec, I, V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    m0 = max(mm - I, 0)
    di = g["x"][mm] - g["x"][m0]
    eo = (g["o"][mm] - g["o"][m0]) - beta["o"] * di
    return _g_set_dir(res, eo, f"기관 순수 {eo:,.0f} (지수 {I}분 증감 {di:+.2f})", "순수 움직임 0")


def _s6_corr(a: list, b: list):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def _s6_signal(points: list, t_sec: int, interval_min: int, window_min: int, threshold: float, gap_hold_sec: int = None) -> dict:
    """S6 외·기 리더+가중(백테스트 v5.49 S6/leader 와 같은 정의).
    리더: 최근 W분 구간(t-W분, t] 안에서 지수 수준값과 주체(외국인/기관) 누적 순매수 수준값의 피어슨 |상관|이 가장 큰 쪽(동률 외국인),
    그 값이 임계 이상이면 리더. 구간 표본이 3개 미만이거나 지수/주체 분산이 0 이면 그 주체는 제외.
    방향: 리더의 최근 I분 증감 부호(+롱/-인버스, 0 이면 무신호). 나머지 두 주체(개인 포함) 중 같은 방향(부호 같고 0 아님) 수 = 수량 배수(1/2), 0 이면 무신호."""
    res = {"d": None, "mult": 1, "why": "", "gap": False}
    I, W = max(int(interval_min), 1), max(int(window_min), 3)
    r = _g_gap_and_grid(points, t_sec, max(I, W), V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    lo = max(mm - W + 1, 0)                       # (t-W분, t] = 1분 격자의 mm-W+1 .. mm
    xs = g["x"][lo:mm + 1]
    sc = {}
    for k in ("f", "o"):
        c = _s6_corr(xs, g[k][lo:mm + 1])
        sc[k] = None if c is None else abs(c)
    nm = {"p": "개인", "f": "외국인", "o": "기관"}
    sc_txt = " / ".join(f"{nm[k]} {('-' if v is None else f'{v:.2f}')}" for k, v in sc.items())
    cand = [(k, v) for k, v in sc.items() if v is not None]
    if not cand:
        res["why"] = f"|상관| 계산 불가(표본 부족/변화 없음) [{sc_txt}] - 무신호"
        return res
    lk, lv = max(cand, key=lambda kv: (kv[1], kv[0] == "f"))
    if lv < threshold:
        res["why"] = f"최고 |상관| {lv:.2f} < 기준 {threshold:.2f} [{sc_txt}] - 무신호"
        return res
    m0 = max(mm - I, 0)
    dl = {c: g[c][mm] - g[c][m0] for c in ("p", "f", "o")}
    if dl[lk] == 0:
        res["why"] = f"리더 {nm[lk]}({lv:.2f}) {I}분 증감 0 [{sc_txt}] - 무신호"
        return res
    d = 1 if dl[lk] > 0 else -1
    same = [nm[c] for c in ("p", "f", "o") if c != lk and dl[c] != 0 and (dl[c] > 0) == (d > 0)]
    if not same:
        res["why"] = f"리더 {nm[lk]}({lv:.2f}) {I}분 증감 {dl[lk]:+,.0f}, 나머지 두 주체가 모두 반대/변화 없음 [{sc_txt}] - 무신호"
        return res
    res["d"], res["mult"] = d, len(same)
    res["why"] = (f"리더 {nm[lk]}({lv:.2f}) {I}분 증감 {dl[lk]:+,.0f}, 같은 방향 {'/'.join(same)}({len(same)}명) → "
                  f"{'롱' if d > 0 else '인버스'} x{len(same)} [{sc_txt}]")
    return res


_g_beta_cache = {}


def _g_get_beta(today_str: str, interval_min: int) -> dict:
    """오늘 이전 모든 날짜로 추정한 주체별 β({p,f,o}). (날짜, I, 이력 날짜목록) 별로 캐시한다(A8n=I60 / A8p=I10 / A7b=I60 이 동시에 쓴다)."""
    I = max(int(interval_min), 1)
    days = _a8_prior_days(today_str)
    key = (today_str, I, tuple(days))
    hit = _g_beta_cache.get(key)
    if hit is not None:
        return hit
    grids = []
    for ds in days:
        try:
            g = _a8_grid(_load_similarity_history(ds).get("points") or [])
            if g is not None and len(g["x"]) >= 30:
                grids.append(g)
        except Exception as e:
            logger.warning(f"[β] {ds} 이력 읽기 실패(β 추정에서 제외): {e}")
    beta = _a8_beta(grids, I)
    if len(_g_beta_cache) > 16:
        _g_beta_cache.clear()
    _g_beta_cache[key] = beta
    logger.info(f"[β] 추정(I={I}분, 지난 {len(grids)}일): " +
                (" / ".join(f"{n} {beta[k]:.2f}" for n, k in (("개인", "p"), ("외국인", "f"), ("기관", "o"))) if beta.get("p") is not None else "이력 없음 - 오늘은 무신호"))
    return beta


# ---------------------------------------------------------------
# ⭐ 2026-10-25 신규: A11 신호 + X 확인 필터. 백테스트(daily_backtest_v5_49.py)의 A11 / xf_state / _xf_wrap 과 같은 규칙.
#   X 상태(방향 d 기준): +1 우호 / -1 비우호 / 0 중립·결측.
#   prog_nonarb·prog_arb : 최근 I분 변화(I=전략 간격)의 부호. 직전 90분 I분 변화 표준편차의 z(0.5)배 이상일 때만 ±1(표본 15개 미만이면 0). 롱=+부호, 인버스=-부호. (역)=뒤집기
#   fut_oi              : 같은 계산, 롱·인버스 모두 같은 부호(증가=우호, 감소=비우호). 방향성 없음
#   spread              : 진입 ETF 호가폭(틱). (매도1-매수1)/호가단위 >= 3 이면 비우호, <= 1 이면 우호
#   rngpos              : 진입 ETF 당일 고저 위치 (현재가-저가)/(고가-저가). >= 0.9 비우호, <= 0.1 우호. (역)=뒤집기
#   모드: block=비우호면 신규·갈아타기 신호 무시(보유 유지) / defend=차단 + 보유 방향이 비우호로 돌아서면 그 평가에서 청산 /
#         boost=우호 ×2, 비우호 ×0.5 / full=차단 + 방어 + 증폭. 값이 없으면(수집 공백) 중립(0)으로 본다.
# ---------------------------------------------------------------
XF_PARAMS = {"z": 0.5, "boost": 2.0, "cut": 0.5, "spread": 3.0, "rng": 0.9, "spread_good": 1.0}      # 백테스트 XF_DEF 와 같은 기본값. ⭐ 2026-10-25: 전부 설정 가능(strategy_tuning.json / 대시보드 tuning)
XF_MAX_AGE_SEC = 300.0           # 마지막 유효값이 이보다 오래되면 결측(백테스트 XF_MAX_AGE)
XF_Z_WINDOW = 90
XF_Z_MIN_N = 15
XF_DIRECTIONAL = ("prog_nonarb", "prog_arb", "rngpos")      # (역) 으로 뒤집을 수 있는 항목(백테스트 XF_CAT 의 방향성 항목)
XF_LABELS = {"prog_nonarb": "비차익프로그램", "prog_arb": "차익프로그램", "fut_oi": "선물미결제약정", "spread": "호가폭", "rngpos": "고저위치"}
XF_MODE_KO = {"block": "차단", "defend": "방어", "boost": "증폭", "full": "통합"}


def _xf_float(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _xf_grid(points: list, field: str, upto_sec: int, n: int):
    """백테스트 xf_grid: 분 격자(09:00+i분) 각 분의 \"그 시각 이하 마지막 유효값\". XF_MAX_AGE_SEC 보다 오래된 값/첫 표본 이전은 NaN. 필드가 한 번도 없으면 None."""
    pts = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts < 9 * 3600 or ts > upto_sec:
            continue
        v = _xf_float(pt.get(field))
        if v is not None:
            pts.append((ts, v))
    if not pts:
        return None
    pts.sort(key=lambda x: x[0])
    out, j = [], -1
    for i in range(n):
        t = 9 * 3600 + i * 60
        while j + 1 < len(pts) and pts[j + 1][0] <= t:
            j += 1
        out.append(float("nan") if (j < 0 or t - pts[j][0] > XF_MAX_AGE_SEC) else pts[j][1])
    return out


def _xf_dz_last(v, m: int, I: int, z: float) -> int:
    """백테스트 _xf_dz 의 m 번째 값: I분 변화 d[m] 의 부호(직전 90분 변화 표준편차 z배 이상일 때만 ±1, 아니면 0)."""
    if v is None or I <= 0 or m < I or m >= len(v):
        return 0

    def dd(j):
        a, b = v[j], v[j - I]
        return (a - b) if (math.isfinite(a) and math.isfinite(b)) else float("nan")
    dm = dd(m)
    if not math.isfinite(dm):
        return 0
    w = [x for x in (dd(j) for j in range(max(I, m - XF_Z_WINDOW), m + 1)) if math.isfinite(x)]
    if len(w) < XF_Z_MIN_N:
        return 0
    mean = sum(w) / len(w)
    sd = math.sqrt(sum((x - mean) ** 2 for x in w) / len(w))
    if sd > 0 and abs(dm) >= z * sd:
        return 1 if dm > 0 else -1
    return 0


def _xf_etf_tick(p: float) -> float:
    """ETF 호가단위(원): 2,000원 미만 1원, 이상 5원(백테스트 _tick)."""
    return 1.0 if p < 2000 else 5.0


def _xf_px_series(points: list, field: str, upto_sec: int, n: int):
    """분 격자 ETF 현재가: 각 분 시각 이하 마지막 양수 표본(첫 표본 이전은 첫 표본 값, 백테스트 rngpos 의 ix clip). 표본이 없으면 None."""
    pts = []
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        v = _xf_float(pt.get(field))
        if 9 * 3600 <= ts <= upto_sec and v is not None and v > 0:
            pts.append((ts, v))
    if not pts:
        return None
    pts.sort(key=lambda x: x[0])
    out, j = [], 0
    for i in range(n):
        t = 9 * 3600 + i * 60
        while j + 1 < len(pts) and pts[j + 1][0] <= t:
            j += 1
        out.append(pts[j][1])
    return out


def _xf_state_ex(points: list, key: str, sg: int, d: int, m: int, interval: int, slot: int):
    """X 항목 key 의 방향 d(+1 롱 / -1 인버스) 기준 (상태, 자료있음). sg=-1 이면 (역).
    자료있음=False 는 필요한 입력값이 그 시각에 비어 중립(0)으로 처리했다는 뜻이다(수집 공백 감지용 - 표본 부족으로 인한 중립은 정상이라 True)."""
    n, P = m + 1, XF_PARAMS
    st, ok = 0, False
    if key in ("prog_nonarb", "prog_arb", "fut_oi"):
        v = _xf_grid(points, key, slot, n)
        ok = bool(v is not None and m >= interval and m < len(v) and math.isfinite(v[m]) and math.isfinite(v[m - interval]))
        s_ = _xf_dz_last(v, m, interval, P["z"])
        st = s_ if (key == "fut_oi" or d > 0) else -s_
    elif key == "spread":
        pre = "k200" if d > 0 else "inv"
        ga, gb = _xf_grid(points, f"{pre}_a1", slot, n), _xf_grid(points, f"{pre}_b1", slot, n)
        if ga is not None and gb is not None and math.isfinite(ga[m]) and math.isfinite(gb[m]) \
                and gb[m] > 0 and ga[m] >= gb[m]:      # 0/역전 호가는 무효 처리(우호 오판 방지)
            ok = True
            a, b = ga[m], gb[m]
            mid = (a + b) / 2
            tk = (a - b) / _xf_etf_tick(mid)
            st = -1 if tk >= P["spread"] else (1 if tk <= P["spread_good"] + 1e-9 else 0)
    elif key == "rngpos":
        pre = "k200" if d > 0 else "inv"
        pxs = _xf_px_series(points, pre, slot, n)
        if pxs is not None:
            px = pxs[m]
            hg, lg = _xf_grid(points, f"{pre}_h", slot, n), _xf_grid(points, f"{pre}_l", slot, n)
            if hg is None or lg is None:                      # 고저 열이 아예 없으면 표본 가격의 누적 최고/최저(백테스트 폴백)
                h, l = max(pxs[:m + 1]), min(pxs[:m + 1])
            else:
                h, l = hg[m], lg[m]
            if math.isfinite(h) and math.isfinite(l):
                ok = True
                if h - l > 0:
                    pos = (px - l) / (h - l)
                    st = -1 if pos >= P["rng"] else (1 if pos <= 1 - P["rng"] else 0)
    if sg < 0 and key in XF_DIRECTIONAL:
        st = -st
    return int(st), ok


def _xf_state(points: list, key: str, sg: int, d: int, m: int, interval: int, slot: int) -> int:
    """_xf_state_ex 의 상태값만(백테스트 xf_state 와 같은 값)."""
    return _xf_state_ex(points, key, sg, d, m, interval, slot)[0]


def _xf_overlay(xf: dict, sig: dict, points: list, slot: int, interval: int, cur_dir: int) -> dict:
    """백테스트 _xf_wrap 과 같은 순서. 반환: sig 복사본(d 가 None 이면 신규 신호 무시, flat=True 면 보유 청산만, mult 는 소수 가능)과 xf_why."""
    items, mode = xf["items"], xf["mode"]
    m = max(int((slot - 9 * 3600) // 60), 0)
    lbl = "+".join(XF_LABELS.get(k, k) + ("(역)" if sg < 0 else "") for k, sg in items) + f" {XF_MODE_KO[mode]}"

    nodata = []

    def comb(dd):
        v = []
        for k, sg in items:
            st_, ok_ = _xf_state_ex(points, k, sg, dd, m, interval, slot)
            v.append(st_)
            if not ok_ and XF_LABELS.get(k, k) not in nodata:
                nodata.append(XF_LABELS.get(k, k))
        if not v:
            return 0
        return -1 if min(v) < 0 else (1 if max(v) > 0 else 0)
    ko = {1: "우호", -1: "비우호", 0: "중립"}
    out = dict(sig)
    out["flat"] = False
    out["xf_block"] = None
    out["xf_nodata"] = nodata

    def _w(txt):
        return txt + (f" ⚠ X 자료 없음({', '.join(nodata)}) - 중립 처리" if nodata else "")
    if mode in ("defend", "full") and cur_dir and comb(cur_dir) < 0:
        out["d"] = None
        out["flat"] = True
        out["xf_why"] = _w(f"X[{lbl}] 보유 {'롱' if cur_dir > 0 else '인버스'} 방향이 비우호 → 방어 청산")
        return out
    d = sig.get("d")
    if not d:
        out["xf_why"] = _w(f"X[{lbl}] 기본 신호 없음 - 필터 적용 안 함")
        return out
    st = comb(d)
    if mode in ("block", "defend", "full") and st < 0:
        out["d"] = None
        out["xf_block"] = d
        out["xf_why"] = _w(f"X[{lbl}] {'롱' if d > 0 else '인버스'} 신호가 비우호 → 차단(보유 유지)")
        return out
    if mode in ("boost", "full"):
        m0 = 1.0 if sig.get("mult") is None else float(sig.get("mult"))
        out["mult"] = m0 * (XF_PARAMS["boost"] if st > 0 else (XF_PARAMS["cut"] if st < 0 else 1.0))
    out["xf_why"] = _w(f"X[{lbl}] {'롱' if d > 0 else '인버스'} 신호 {ko[st]}" + (f" → 수량 x{out['mult']:g}" if abs(float(out.get('mult') or 1) - 1.0) > 1e-9 else ""))
    return out


def _g_zd(g: dict, c: str, m: int, I: int, L: int = 90, minn: int = 15) -> float:
    """백테스트 zd(g, c, m, I): 최근 L분 I분 증감 시계열에서 마지막 값의 z. 표본 부족/분산 0 이면 0."""
    lo = max(I, m - L)
    if m + 1 - lo < minn:
        return 0.0
    v = [g[c][i] - g[c][i - I] for i in range(lo, m + 1)]
    mean = sum(v) / len(v)
    sd = math.sqrt(sum((x - mean) ** 2 for x in v) / len(v))
    return float((v[-1] - mean) / sd) if sd > 0 else 0.0


def _a11_signal(points: list, t_sec: int, interval_min: int, gap_hold_sec: int = None) -> dict:
    """A11 최대이상치 주체: 개인·외국인·기관의 I분 증감 z 중 |z| 가 가장 큰 주체(동률은 개인>외국인>기관)를 골라, 개인이면 반대 방향 / 외·기면 같은 방향. 모두 0 이면 무신호."""
    res = {"d": None, "mult": 1, "why": "", "gap": False}
    I = max(int(interval_min), 1)
    r = _g_gap_and_grid(points, t_sec, I, V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    cols = ("p", "f", "o")
    z = [_g_zd(g, c, mm, I) for c in cols]
    j = max(range(3), key=lambda k: abs(z[k]))
    nm = ("개인", "외국인", "기관")
    txt = " / ".join(f"{nm[k]} z{z[k]:+.2f}" for k in range(3))
    if abs(z[j]) == 0:
        res["why"] = f"{txt} → 모두 0 - 무신호"
        return res
    dv = g[cols[j]][mm] - g[cols[j]][max(mm - I, 0)]
    if dv == 0:
        res["why"] = f"{txt} → 최대 이상치 {nm[j]}의 I분 증감 0 - 무신호"
        return res
    d0 = 1 if dv > 0 else -1
    d = -d0 if j == 0 else d0
    res["d"] = d
    res["why"] = f"{txt} → 최대 {nm[j]}({'반대' if j == 0 else '추종'}) → {'롱' if d > 0 else '인버스'}"
    return res


def _c3_signal(points: list, slot: int, spec: dict, today_str: str) -> dict:
    """합의 전략: 하위 전략(A2/A4/V)별로 09:50부터 slot 까지 자기 간격 평가를 재생해 \"유지 방향\"(마지막 유효 신호, 없으면 0)을 구하고
    min_agree 개 이상이 같은 방향이면 그 방향(d), 아니면 flat(보유 중이면 청산만)."""
    shift = _open_shift_sec(today_str)
    last = _secs(spec["last_eval"])
    fns = {"a2": lambda p, s, iv: _a2_signal(p, s, iv), "a4": lambda p, s, iv: _a4_signal(p, s, iv),
           "v": lambda p, s, iv: _v_signal(p, s, interval_min=iv)}
    dirs, tags, hists = [], [], []
    for kind, iv, first in spec["subs"]:
        cur, t = 0, _secs(first) + shift
        hists.append([])
        while t <= slot and t <= last:
            try:
                r = fns[kind](points, t, iv)
            except Exception as e:
                logger.warning(f"[합의] {kind} {_b8b_hms(t)} 신호 계산 실패(무시): {e}")
                r = {}
            if not r.get("gap") and r.get("d") is not None:
                cur = r["d"]
            hists[-1].append((t, cur))
            t += max(int(iv), 1) * 60
        dirs.append(cur)
        tags.append(f"{kind.upper()}{'롱' if cur > 0 else '인버스' if cur < 0 else '-'}")
    need = int(spec.get("min_agree", 2))
    up, dn = sum(1 for x in dirs if x > 0), sum(1 for x in dirs if x < 0)
    why = " ".join(tags) + f" (롱 {up} / 인버스 {dn}, 합의 {need}개 이상)"

    def target(t_: int) -> int:
        ds = [next((c for ts, c in reversed(h) if ts <= t_), 0) for h in hists]
        u, n = sum(1 for x in ds if x > 0), sum(1 for x in ds if x < 0)
        return 1 if (u >= need and u > n) else (-1 if (n >= need and n > u) else 0)

    g = target(slot)
    if len(hists) >= 3 and _cons_vetoed(target, points, slot, g):
        return {"d": None, "flat": True, "mult": 1, "why": why + " → 합의 발생 시 30분 지수가 반대 - 진입 금지", "gap": False}
    if up >= need and up > dn:
        return {"d": 1, "mult": 1, "why": why + " → 롱", "gap": False}
    if dn >= need and dn > up:
        return {"d": -1, "mult": 1, "why": why + " → 인버스", "gap": False}
    return {"d": None, "flat": True, "mult": 1, "why": why + " → 합의 없음(보유 시 청산)", "gap": False}


# ⭐ 2026-10-29 신규: 합의 N종(kind="cn"). 하위 전략별 "유지 방향"을 하루 단위 캐시로 증분 계산(매분 처음부터 재생하지 않는다).
_CN_CACHE: dict = {}    # (날짜, 하위전략) -> {"next": 다음 평가 시각(초), "cur": 현재 유지 방향, "hist": [(시각, 방향)...], "last_slot": 마지막 조회 슬롯}


def _cn_sub_plan(sub: str, shift: int) -> tuple:
    """하위 전략의 (첫 평가 초, 마지막 평가 초, 간격 분). b8b 는 전용 상수, 나머지는 V_VARIANTS 정의를 따른다."""
    if sub == "b8b":
        return _secs(B8B_FIRST_EVAL) + shift, _secs(B8B_LAST_EVAL), int(B8B_INTERVAL_MIN)
    if sub == "a10b":
        return _secs(A10B_FIRST_EVAL) + shift, _secs(A10B_LAST_EVAL), int(A10B_INTERVAL_MIN)
    if sub == "s4":                                    # H11컷: S4_LAST_ENTRY(14:30) 이상 평가 없음 → 마지막 평가 14:29:59
        return _secs(S4_FIRST_EVAL) + shift, _secs(S4_LAST_ENTRY) - 1, int(S4_INTERVAL_MIN)
    if sub == "a7a":
        return _secs(A7A_FIRST_EVAL) + shift, _secs(A7A_LAST_EVAL), int(A7A_INTERVAL_MIN)
    if sub == "a8":
        return _secs(A8_FIRST_EVAL) + shift, _secs(A8_LAST_EVAL), int(A8_INTERVAL_MIN)
    if sub in CN_EXTRA_SUBS:                           # ⭐ 2026-11-17: 조합 1위 전용 하위(a2_45 / a4_10)
        sp = CN_EXTRA_SUBS[sub]
        return _secs(sp["first_eval"]) + shift, _secs(sp["last_eval"]), int(sp["interval"])
    sp = V_VARIANTS[sub]
    return _secs(sp["first_eval"]) + shift, _secs(sp["last_eval"]), int(sp["interval"])


def _cn_eval_ts(points: list, t: int) -> int:
    best = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= t and (best is None or ts < best):
            best = ts
    return best if best is not None else t


def _cn_extra_signal(sub: str, points: list, t: int, iv: int, shift: int, ets: Optional[int] = None) -> dict:
    """⭐ 2026-11-17: 합의 하위 전용(CN_EXTRA_SUBS) 신호. a2/a4/s6 는 평가 슬롯 t, a10b 는 평가 표본 시각 ets 를 쓴다(단독 전략과 같은 호출).
    a10b_5_2 = A10b I5 2표 일치(실매매 A10B_MIN_VOTES / 리포트 합의의 3표와 무관하게 조합 2위 정의대로 2표 고정), s6_60_60_30 = S6 관찰창 60분·임계 0.30."""
    sp = CN_EXTRA_SUBS[sub]
    kind = sp["kind"]
    if kind == "a2":
        return _a2_signal(points, t, iv)
    if kind == "a4":
        return _a4_signal(points, t, iv)
    if kind == "s6":
        return _s6_signal(points, t, iv, int(sp["window"]), float(sp["threshold"]))
    if kind == "a10b":
        return _a10b_signal(points, t if ets is None else ets, tol=A10B_TOL, interval_min=iv, min_votes=int(sp.get("min_votes", 2)), open_shift_sec=shift)
    return {"d": None, "mult": 1, "why": f"알 수 없는 하위 종류 {kind}", "gap": False}


def _cn_sub_signal(sub: str, points: list, t: int, iv: int, cur: int, shift: int, today_str: str) -> dict:
    if sub == "b8b":
        return _b8b_signal(points, _cn_eval_ts(points, t), edge=B8B_EDGE, interval_min=iv, min_votes=B8B_MIN_VOTES, open_shift_sec=shift)
    if sub == "a10b":
        return _a10b_signal(points, _cn_eval_ts(points, t), tol=A10B_TOL, interval_min=iv, min_votes=A10B_MIN_VOTES, open_shift_sec=shift)
    if sub == "s4":
        return _s4_signal(points, _cn_eval_ts(points, t), interval_min=iv, window_min=S4_WINDOW_MIN, threshold=S4_THRESHOLD, open_shift_sec=shift)
    if sub == "a7a":
        return _a7a_signal(points, t, _a7a_get_beta(today_str, iv), interval_min=iv)
    if sub == "a8":
        return _a8_signal(points, t, _a8_get_beta(today_str, iv), interval_min=iv)
    if sub in CN_EXTRA_SUBS:                           # ⭐ 2026-11-17: 조합 1·2위 전용 하위 - _g_signal / 해당 단독 전략과 같은 호출
        return _cn_extra_signal(sub, points, t, iv, shift, _cn_eval_ts(points, t))
    sp = V_VARIANTS[sub]
    sig = _g_signal(sub, points, t, _cn_eval_ts(points, t) if sp["kind"] == "s4" else t, iv, {}, today_str)
    if not sig.get("gap") and sp.get("xf"):
        sig = _xf_overlay(sp["xf"], sig, points, t, iv, cur)
    return sig


def _cn_a8_step(st: dict, points: list, t: int, sig: dict) -> int:
    """A8 하위 전략의 유지 방향(손절 H10 포함). 진입가는 평가 표본의 ETF 가격(전용 틱과 같은 기준)."""
    cur = st["cur"]
    if sig.get("gap"):
        return cur
    d = sig.get("d")
    cpx = _a8_cur_px(points, t, cur) if cur else None
    act, nb = _a8_h10_step(cur, st.get("entry"), cpx, d, st.get("blk", 0))
    if act == "blocked":
        return cur
    if act == "signal":
        st["blk"] = nb
    if act == "flat":                                  # 손절: 청산만 하고 같은 방향 재진입 금지 시작
        st["blk"], st["entry"] = nb, None
        return 0
    if d is None or d == cur:
        return cur
    ets = _cn_eval_ts(points, t)
    px = None
    for pt in points:
        try:
            if _secs(pt["t"]) == ets:
                px = pt.get("k200" if d > 0 else "inv")
                break
        except Exception:
            continue
    st["entry"] = float(px) if px else _a8_cur_px(points, t, d)
    return 1 if d > 0 else -1


def _cn_advance(sub: str, points: list, slot: int, shift: int, today_str: str) -> None:
    """하위 전략 sub 를 slot 시각까지 평가해 캐시를 앞으로 진행시킨다(시간이 되감기면 처음부터 다시)."""
    for k in [k for k in _CN_CACHE if k[0] != today_str]:
        _CN_CACHE.pop(k, None)                         # 지난 날짜 캐시 정리
    first, last, iv = _cn_sub_plan(sub, shift)
    key = (today_str, sub)
    st = _CN_CACHE.get(key)
    if st is None or slot < st["last_slot"] or st.get("shift") != shift:
        st = {"next": first, "cur": 0, "hist": [], "last_slot": slot, "shift": shift}
        _CN_CACHE[key] = st
    st["last_slot"] = slot
    step = max(iv, 1) * 60
    while st["next"] <= slot and st["next"] <= last:
        t = st["next"]
        try:
            sig = _cn_sub_signal(sub, points, t, iv, st["cur"], shift, today_str)
        except Exception as e:
            logger.warning(f"[합의N] {sub} {_b8b_hms(t)} 신호 계산 실패(무시): {e}")
            sig = {"gap": True}
        new = st["cur"]
        if sub == "a8":
            new = _cn_a8_step(st, points, t, sig)       # H10 손절·재진입 금지까지 반영
        elif sig.get("gap"):
            pass
        elif sig.get("flat"):
            new = 0
        elif sig.get("d") is not None:
            new = 1 if sig["d"] > 0 else -1
        if new != st["cur"]:
            st["hist"].append((t, new))
            st["cur"] = new
        st["next"] += step


def _cn_dir_at(sub: str, t: int, today_str: str) -> int:
    st = _CN_CACHE.get((today_str, sub))
    if not st:
        return 0
    d = 0
    for ts, dd in st["hist"]:
        if ts <= t:
            d = dd
        else:
            break
    return d


def _cn_lost_today(vid: str) -> bool:
    """당일 이 합의 전략의 실현손익이 마이너스인지(원장 기준). 조회 실패 시 False(기본 규칙 유지)."""
    try:
        return float(_load_strategy_ledger()["strategies"][vid]["realized"]) < 0
    except Exception:
        return False


def _cn_signal(points: list, slot: int, spec: dict, today_str: str) -> dict:
    """합의 N종 신호(_cn_signal_core)에 SW 09:50 전환형(hand) C7 레그의 비중 축소 요청(reduce_mult)을 덧붙인다.
    reduce_mult: 10:00 판정 뒤 이 레그가 목표로 할 수량 배수(풀 비중 x2 → x1). 엔진이 같은 방향 보유 중일 때 부분 청산한다."""
    sig = _cn_signal_core(points, slot, spec, today_str)
    try:
        if spec.get("dyn") == "swv" and spec.get("leg") == "c" and spec.get("hand") and isinstance(sig, dict):
            if slot >= _secs(SW_JUDGE_TIME) + _open_shift_sec(today_str):
                _pl = _swv_plan(spec["swv"], points, slot, today_str)
                if "c7" in _pl["legs"] and _pl["legs"] and not (_pl.get("gate") is not None and _pl["gate"] <= 1e-9):      # 게이트 0 은 _swv_prepare 의 전량 청산 신호가 처리
                    _m = 2.0 / len(_pl["legs"]) * (1.0 if _pl.get("gate") is None else _pl["gate"])
                    if _m < 2.0 - 1e-9:
                        sig = dict(sig, reduce_mult=_m)
    except Exception as e:
        logger.warning(f"[SW변형] 비중 축소 판단 실패(무시): {e}")
    return sig


def _cn_signal_core(points: list, slot: int, spec: dict, today_str: str) -> dict:
    """합의 N종: 하위 전략의 유지 방향 중 min_agree 개 이상이 같은 방향이면 그 방향, 아니면 flat(보유 중이면 청산만).
    confirm>1 이면 같은 목표 방향이 confirm 분 연속일 때만 d 를 돌려주고, 그 전에는 d=None(보유 유지)으로 둔다. 합의 소멸(flat)은 확인 없이 즉시."""
    shift = _open_shift_sec(today_str)
    subs = tuple(spec["subs"])
    dn_subs = ()
    if spec.get("dyn") == "cb3":                     # ⭐ 2026-11-08: CB3 동적 합의 - 하위 6종은 리포트 기준 통계의 직전 거래일까지 선정
        sel = _cb3_live_selection(today_str)
        if not sel:
            return {"d": None, "flat": True, "mult": 1, "why": "CB3 선정 없음(자료 부족 또는 선정 파일 없음) → 무포지션", "gap": False}
        subs, dn_subs = tuple(sel["act"]), tuple(sel.get("dn") or ())
    sw_mult = 1.0
    zt = ""
    if spec.get("dyn") in ("swc", "swx"):          # ⭐ 2026-11-13: SW 10시 스위치 - 10:00 지수 판정(상승/하락/데드존)으로 레그 구성을 정한다
        zone, gap, t_judge = _sw_zone(points, today_str)
        zt = {"up": "상승 판정", "dn": "하락 판정", "dead": "데드존", "none": "판정 불가"}[zone] + (f" 10시 괴리 {gap:+.3f}%" if gap == gap else "")
        if slot < t_judge:
            return {"d": None, "flat": True, "mult": 1, "why": f"SW 10시 판정 전({_b8b_hms(t_judge)} 이후 평가) → 무포지션", "gap": False}
        if spec["dyn"] == "swx":
            if zone not in ("up", "dn"):
                return {"d": None, "flat": True, "mult": 1, "why": f"SW {zt} → 전환 레그 없음(C7 레그 단독)", "gap": False}
            subs = ("a7b",) if zone == "up" else ("a8p",)
            spec = dict(spec, min_agree=1, confirm=1)      # 전환 레그는 하위 전략 1종의 유지 방향을 그대로 따른다(합의·확인 없음)
        else:
            sw_mult = 1.0 if zone in ("up", "dn") else 2.0      # 데드존/판정불가: C7 레그가 전액(레그 수량 x2)
    if spec.get("dyn") == "swv":                    # ⭐ 2026-11-14: SW 변형(레그별 구성은 _swv_plan)
        _r = _swv_prepare(spec, points, slot, today_str)
        if _r.get("early") is not None:
            return _r["early"]
        subs, spec, sw_mult, zt = _r["subs"], _r["spec"], _r["mult"], _r["zt"]
    need = int(spec.get("min_agree", 2))
    conf = max(int(spec.get("confirm", 1)), 1)
    qm = float(spec.get("qty_mult") or 1) * sw_mult          # ⭐ 2026-10-31: 분산 전략은 고정수량의 1/3 로 진입(진입 신호의 mult)
    for sb in subs:
        _cn_advance(sb, points, slot, shift, today_str)

    def target(t: int) -> tuple:
        ds = [_cn_dir_at(sb, t, today_str) for sb in subs]
        up, dn = sum(1 for x in ds if x > 0), sum(1 for x in ds if x < 0)
        if up >= need and up > dn:
            if dn_subs and spec.get("long_req") and not any(_cn_dir_at(sb, t, today_str) > 0 for sb in dn_subs) \
                    and not (spec.get("lr_exempt") and _cb3_above_open(points, t)):
                return 0, ds, up, dn                 # 롱 요구: 하락 전용 중 롱이 하나도 없으면(시가 아래) 롱 금지
            return 1, ds, up, dn
        if dn >= need and dn > up:
            return -1, ds, up, dn
        return 0, ds, up, dn

    tgt, ds, up, dn = target(slot)
    tags = " ".join(f"{sb.upper()}{'롱' if x > 0 else '인버스' if x < 0 else '-'}" for sb, x in zip(subs, ds))
    why = (f"[SW {zt}] " if zt else "") + tags + f" (롱 {up} / 인버스 {dn}, 합의 {need}개 이상)"
    if tgt == 0:
        return {"d": None, "flat": True, "mult": 1, "why": why + " → 합의 없음(보유 시 청산)", "gap": False}
    if spec.get("re_dir") and tgt == int(spec.get("re_dir")):       # ⭐ 2026-11-14: C7 재진입 선택(합의 소멸 청산 후 같은 방향은 새 합의를 더 오래 확인)
        conf = max(conf, int(spec.get("re_confirm") or conf))
        why += f" [재진입 재확인 {conf}분]"
    if len(subs) >= 3 and _cons_vetoed(lambda t_: target(t_)[0], points, slot, tgt):
        return {"d": None, "flat": True, "mult": 1, "why": why + " → 합의 발생 시 30분 지수가 반대 - 진입 금지", "gap": False}
    for k in range(1, conf):
        if target(slot - 60 * k)[0] != tgt:
            return {"d": None, "mult": 1, "why": why + f" → {'롱' if tgt > 0 else '인버스'} 후보(확인 {conf}분 대기)", "gap": False}
    return {"d": tgt, "mult": qm, "why": why + f" → {'롱' if tgt > 0 else '인버스'}", "gap": False}


_SWV_PLAN_CACHE: dict = {}


def _swv_flow_at(points: list, t0: int) -> tuple:
    """⭐ 2026-11-14: t0(10:00) 이하 마지막 유효 표본(외국인·기관 값이 모두 있는)의 (외국인, 기관) 누적 순매수. 없으면 (nan, nan). 부호만 쓴다(임계값 없음)."""
    best = None
    for pt in points or []:
        try:
            ts = _secs(pt["t"])
            if ts > t0 or pt.get("frgn") is None or pt.get("orgn") is None:
                continue
            f, o = float(pt["frgn"]), float(pt["orgn"])
        except Exception:
            continue
        if f != f or o != o:
            continue
        if best is None or ts >= best[0]:
            best = (ts, f, o)
    return (best[1], best[2]) if best else (float("nan"), float("nan"))


def _swv_c7_pos(points: list, slot: int, t0: int, shift: int, today_str: str) -> int:
    """⭐ 2026-11-14: C7(합의7)을 09:50 부터 풀 비중으로 운용했다면 t0(10:00) 에 들고 있을 방향(+1 롱 / -1 인버스 / 0 없음).
    실제 C7 레그 엔진과 같은 규칙(2표 이상·합의 소멸 즉시 청산·새 방향 2분 확인)을 분 단위로 재현한다."""
    c7 = V_VARIANTS["c7"]
    need, conf = int(c7.get("min_agree", 2)), max(int(c7.get("confirm", 1)), 1)
    for sb in SWV_C7_SUBS:
        _cn_advance(sb, points, slot, shift, today_str)

    def tg(t_: int) -> int:
        ds = [_cn_dir_at(sb, t_, today_str) for sb in SWV_C7_SUBS]
        up, dn = sum(1 for x in ds if x > 0), sum(1 for x in ds if x < 0)
        if up >= need and up > dn:
            return 1
        if dn >= need and dn > up:
            return -1
        return 0
    pos, t_ = 0, _secs("09:50:00") + shift
    while t_ <= t0:
        g = tg(t_)
        if _cons_vetoed(tg, points, t_, g):
            g = 0
        if g == 0:
            pos = 0
        elif all(tg(t_ - 60 * k) == g for k in range(1, conf)):
            pos = g
        t_ += 60
    return pos


def _swv_plan(name: str, points: list, slot: int, today_str: str) -> dict:
    """⭐ 2026-11-14: SW 변형 name 의 오늘 레그 구성(하루 1회 10:00 자료로 고정·캐시). 반환 {"legs": ("c7","a7b"|"a8p")의 부분 튜플, "why": 설명}.
    legs 가 2개면 각 레그 수량 x1, 1개면 그 레그 x2, 비면 무거래. 판정·수급은 모두 10:00 이하 자료만 쓴다(결과를 본 뒤 바꾸지 않는 고정 규칙)."""
    key = (today_str, name)
    hit = _SWV_PLAN_CACHE.get(key)
    if hit is not None:
        return hit
    if len(_SWV_PLAN_CACHE) > 400:
        _SWV_PLAN_CACHE.clear()
    shift = _open_shift_sec(today_str)
    t0 = _secs(SW_JUDGE_TIME) + shift
    zone, gap, _tj = _sw_zone(points, today_str)
    is_up, is_dn = zone == "up", zone == "dn"
    up_legs, dn_legs = ("c7", "a7b"), ("c7", "a8p")
    base = up_legs if is_up else (dn_legs if is_dn else ("c7",))
    f10, o10 = _swv_flow_at(points, t0)
    ok_k = (o10 == o10) and o10 > 0
    ok_kf = ok_k and (f10 == f10) and f10 > 0
    zt = {"up": "상승 판정", "dn": "하락 판정", "dead": "데드존", "none": "판정 불가"}[zone] + (f" 10시 괴리 {gap:+.3f}%" if gap == gap else "")
    ft = (f" 기관 {o10:+,.0f}" if o10 == o10 else " 수급 자료 없음") + (f" 외국인 {f10:+,.0f}" if f10 == f10 else "")
    legs, extra = base, ""
    if name == "tri":
        _cn_advance("a7b", points, slot, shift, today_str)
        a7d = _cn_dir_at("a7b", t0, today_str)
        if is_up and a7d < 0:
            legs, extra = ("c7",), " · A7b 인버스 → C7 단독(삼각)"
    elif name in ("fl", "flh"):
        if f10 == f10 and o10 == o10:
            legs, zt, extra = (up_legs if (f10 + o10) > 0 else dn_legs), "수급판정", f" · 외국인+기관 {f10 + o10:+,.0f}"
        else:
            legs, zt, extra = ("c7",), "수급판정", " · 수급 자료 없음 → C7 단독"
    elif name in ("ki", "kf"):
        okx = ok_k if name == "ki" else ok_kf
        if is_up and not okx:
            legs, extra = ("c7",), f" ·{ft} 조건 미충족 → C7 단독"
    elif name in ("kix", "kfx"):
        okx = ok_k if name == "kix" else ok_kf
        legs = (("a7b",) if okx else ()) if is_up else (("a8p",) if is_dn else ())
        extra = f" ·{ft}" + ("" if legs else " → 무거래")
    elif name in ("cl", "clu", "ck1", "ck2", "ck1u", "ck2u"):
        c7d = _swv_c7_pos(points, slot, t0, shift, today_str)
        cl_up = is_up and c7d > 0
        okx = True if name in ("cl", "clu") else (ok_k if name in ("ck1", "ck1u") else ok_kf)
        down_keeps = name in ("clu", "ck1u", "ck2u")                # 하락 판정도 C7 유지하는 '상승만' 변형
        if cl_up and okx:
            legs = up_legs
        elif is_dn and not down_keeps:
            legs = dn_legs
        else:
            legs = ("c7",)
        extra = f" · 09:50 C7 {'롱' if c7d > 0 else ('인버스' if c7d < 0 else '없음')}" + ("" if name in ("cl", "clu") else ft)
    gate = None
    if name in SWPC_GATE_NAMES:           # ⭐ 2026-11-22: SW + 개인 반대매매 게이트(충돌일 비중 축소)
        _gt = _swpc_gate(points, today_str, zone)
        gate, extra = _gt["scale"], extra + " · " + _gt["txt"]
    names = {"c7": "C7", "a7b": "A7b", "a8p": "A8p"}
    plan = {"legs": tuple(legs), "why": f"{zt}{extra} → " + ("+".join(names[x] for x in legs) if legs else "무거래"), "gate": gate}
    _SWV_PLAN_CACHE[key] = plan
    logger.info(f"[SW변형 {SWV_LABELS.get(name, name)}] 오늘 구성: {plan['why']}")
    return plan


def _swv_prepare(spec: dict, points: list, slot: int, today_str: str) -> dict:
    """⭐ 2026-11-14: SW 변형 레그의 _cn_signal 준비. {"early": 신호} 이면 그대로 반환, 아니면 {"subs","spec","mult","zt"}."""
    name, leg, hand = spec["swv"], spec["leg"], bool(spec.get("hand"))
    label = SWV_LABELS.get(name, name)
    t0 = _secs(SW_JUDGE_TIME) + _open_shift_sec(today_str)

    def early(why):
        return {"early": {"d": None, "flat": True, "mult": 1, "why": why, "gap": False}}
    if name == "pre":
        if slot >= t0:
            return early("SW 사전C7: 10:00 전량 청산 구간 종료 → 무포지션")
        return {"subs": SWV_C7_SUBS, "spec": spec, "mult": 2.0, "zt": "사전C7 09:50~10:00 풀 비중"}
    if slot < t0:
        if leg == "c" and hand:
            return {"subs": SWV_C7_SUBS, "spec": spec, "mult": 2.0, "zt": f"{label} 09:50 C7 풀 비중(10:00 전환 대기)"}
        return early(f"SW {label} 10시 판정 전({_b8b_hms(t0)} 이후 평가) → 무포지션")
    plan = _swv_plan(name, points, slot, today_str)
    legs = plan["legs"]
    mult = 2.0 / len(legs) if legs else 1.0
    zt = f"{label} {plan['why']}"
    _g = plan.get("gate")
    if _g is not None and legs:             # ⭐ 2026-11-22: PC게이트 충돌일 - 0 이면 SW 생략(보유 중이면 청산), 그 외 비중 x 배수
        if _g <= 1e-9:
            return early(f"{zt} → PC 충돌, SW 생략")
        mult *= _g
    if leg == "c":
        if "c7" not in legs:
            return early(f"{zt} → C7 레그 없음")
        return {"subs": SWV_C7_SUBS, "spec": spec, "mult": mult, "zt": zt}
    xs = "a7b" if "a7b" in legs else ("a8p" if "a8p" in legs else None)
    if xs is None:
        return early(f"{zt} → 전환 레그 없음")
    return {"subs": (xs,), "spec": dict(spec, min_agree=1, confirm=1), "mult": mult, "zt": zt}


def _sw_zone(points: list, today_str: str) -> tuple:
    """⭐ 2026-11-13: SW 10시 판정. (구간 up/dn/dead/none, 10시 괴리 %, 판정 시각 초). 시가 = 첫 유효 지수, 10시 = 판정 시각 이하 마지막 유효 지수.
    표본 이력이 결정하므로(캐시 없음) 재시작해도 같은 값이다. 유효 지수가 2개 미만이면 none(백테스트의 판정불가 → C7 단독)."""
    t0 = _secs(SW_JUDGE_TIME) + _open_shift_sec(today_str)
    ser = _cx_idx_series(points, t0)
    if len(ser) < 2:
        return "none", float("nan"), t0
    op, px = ser[0][1], ser[-1][1]
    gap = (px / op - 1.0) * 100.0
    if abs(gap) < SW_DEAD_PCT:
        return "dead", gap, t0
    return ("up" if px >= op else "dn"), gap, t0


def _swpc_pc_dir(points: list, today_str: str) -> tuple:
    """⭐ 2026-11-22: SW 판정 시각(10:00)에 개인 반대매매가 들고 있을 방향(리포트 v1.13.85 와 같은 규칙).
    09:50 슬롯의 개인 반대 신호(직전 W분 개인 순매수 증가→인버스 -1 / 감소→KODEX200 +1)가 있으면 그 방향, 없으면 10:00 슬롯 신호, 둘 다 없으면 0(보유 없음).
    진입 후 최소 보유 30분 때문에 10:00 까지는 갈아타기가 없으므로 두 슬롯으로 충분하다. 반환 (방향, 신호 시각)."""
    shift = _open_shift_sec(today_str)
    W = max(int(SWPC_GATE_W), 1)
    for hhmm in ("09:50:00", SW_JUDGE_TIME):
        try:
            r = _pce_calc(points, _secs(hhmm) + shift, W, 30, {}, "base")
        except Exception as e:
            logger.warning(f"[SW PC게이트] {hhmm} 개인 반대 신호 계산 실패(무방향 처리): {e}")
            continue
        if r.get("d") in (1, -1):
            return int(r["d"]), hhmm
    return 0, ""


def _swpc_gate(points: list, today_str: str, zone: str) -> dict:
    """⭐ 2026-11-22: SW + 개인 반대매매 게이트 판정(하루 1회 고정). {"scale": 충돌일이면 비중 배수(0~1) / 아니면 None, "dir": PC 방향, "txt": 설명}.
    충돌 = 상승 판정인데 PC 가 인버스, 또는 하락 판정인데 PC 가 롱. 데드존·판정 불가·PC 무방향이면 게이트 없음(기본 SW)."""
    hit = _SWPC_GATE_CACHE.get(today_str)
    if hit is not None:
        return hit
    if len(_SWPC_GATE_CACHE) > 60:
        _SWPC_GATE_CACHE.clear()
    res = {"scale": None, "dir": 0, "txt": ""}
    if zone not in ("up", "dn"):
        res["txt"] = "PC게이트 해당 없음(데드존/판정 불가)"
    else:
        d, _at = _swpc_pc_dir(points, today_str)
        res["dir"] = d
        jt = "상승" if zone == "up" else "하락"
        pn = "롱" if d > 0 else ("인버스" if d < 0 else "없음")
        if d == 0:
            res["txt"] = f"PC(개인반대) 방향 없음 → 게이트 미적용({jt} 판정 그대로)"
        elif (d > 0) == (zone == "up"):
            res["txt"] = f"PC {pn} = {jt} 판정 일치 → 기본 SW"
        else:
            sc = min(max(float(SWPC_GATE_SCALE), 0.0), 1.0)
            res["scale"] = sc
            res["txt"] = f"PC {pn} ≠ {jt} 판정 충돌 → SW 비중 x{sc:g}" + (" (그날 SW 생략)" if sc <= 1e-9 else "")
    _SWPC_GATE_CACHE[today_str] = res
    logger.info(f"[SW PC게이트] {today_str} {res['txt']}")
    return res


def _cb3_above_open(points: list, t: int) -> bool:
    """CB3 롱 요구 면제: t 시각 이하 마지막 유효 지수가 첫 유효 지수(시가)보다 높은지."""
    ser = _cx_idx_series(points, 10 ** 6)
    if len(ser) < 2:
        return False
    ref = ser[0][1]
    last = None
    for ts, v in ser:
        if ts <= t:
            last = v
        else:
            break
    return last is not None and last > ref


def _cb3_live_selection(today_str: str) -> Optional[dict]:
    """장중 CB3 선정: 오늘 이전 거래일까지의 자료로 만든 선정만 쓴다(strategy_report_stats.json 의 cb3sel[오늘] 또는 cb3next).
    반환 {"act": 6종, "dn": 하락 전용, ...} 또는 None."""
    try:
        rb = _rb_load() or {}
        nx = rb.get("cb3next")
        prev = None                                    # 직전 거래일(선정 기준일과 같아야 한다 - 갱신이 빠져 오래된 선정이면 무포지션)
        try:
            dd = date.fromisoformat(today_str) - timedelta(days=1)
            for _ in range(15):
                if is_trading_day(dd):
                    prev = dd.isoformat()
                    break
                dd -= timedelta(days=1)
        except Exception:
            prev = None
        if isinstance(nx, dict) and nx.get("act") and prev and str(nx.get("after") or "") == prev:
            return nx
        if isinstance(nx, dict) and nx.get("act") and str(nx.get("after") or "") < today_str:
            logger.warning(f"[CB3] 선정 기준일({nx.get('after')})이 직전 거래일({prev})과 달라 사용하지 않음 - 무포지션(--rb-refresh 필요)")
        one = (rb.get("cb3sel") or {}).get(today_str)
        if isinstance(one, dict) and one.get("act"):
            return one
    except Exception as e:
        logger.warning(f"[CB3] 선정 읽기 실패(무포지션): {e}")
    return None


def _cx_idx_series(points: list, upto_ts: int) -> list:
    """[(초, 지수)] - upto_ts 이하의 유효 지수 표본(idx 없음/stale_idx 제외), 시각순."""
    out = []
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts > upto_ts or pt.get("idx") is None or pt.get("stale_idx"):
            continue
        try:
            v = float(pt["idx"])
        except Exception:
            continue
        if v > 0:
            out.append((ts, v))
    out.sort(key=lambda x: x[0])
    return out


def _cx_exit_reason(points: list, eval_ts: int, pos_dir: int, entry_ts: int, spec: dict) -> Optional[str]:
    """⭐ 2026-10-31: 분산 전략(m7/m11/m5)의 청산 필터. 보유 중이고 필터에 걸리면 사유 문자열, 아니면 None.
    ① 고점/저점 이격: 진입 표본(entry_ts)부터 지금까지의 지수 고점(롱)에서 peak_dd_pct% 하락 / 저점(인버스)에서 peak_dd_pct% 상승.
    ② 역모멘텀: 최근 rev_mom_min 분(표본 기준) 지수 변화가 포지션 반대 방향으로 rev_mom_pct% 이상(롱: 하락, 인버스: 상승).
    평가 시각 표본에 유효한 지수가 없으면(V_SLOT_LAG_SEC 초 넘게 낡음) 판단하지 않는다(보유 유지)."""
    if pos_dir == 0:
        return None
    ser = _cx_idx_series(points, eval_ts)
    if not ser or eval_ts - ser[-1][0] > V_SLOT_LAG_SEC:
        logger.warning(f"[분산 청산필터] {_b8b_hms(eval_ts)} 유효한 지수 표본이 없거나 낡음 - 이번 분은 필터 판단 보류(보유 유지)")
        return None
    cur_ts, cur = ser[-1]
    pk = float(spec.get("peak_dd_pct") or 0)
    if pk > 0:
        seg = [v for ts, v in ser if ts >= entry_ts] or [cur]
        if pos_dir > 0:
            hi = max(seg)
            dd = (cur / hi - 1.0) * 100.0
            if dd <= -pk + 1e-9:
                return f"고점 이격 {dd:+.2f}% (진입 후 고점 {hi:,.2f} → {cur:,.2f}, 기준 -{pk:g}%)"
        else:
            lo = min(seg)
            up = (cur / lo - 1.0) * 100.0
            if up >= pk - 1e-9:
                return f"저점 이격 {up:+.2f}% (진입 후 저점 {lo:,.2f} → {cur:,.2f}, 기준 +{pk:g}%)"
    rp, rm = float(spec.get("rev_mom_pct") or 0), int(spec.get("rev_mom_min") or 0)
    if rp > 0 and rm > 0:
        ref = None
        for ts, v in ser:
            if ts <= cur_ts - rm * 60:
                ref = v
            else:
                break
        if ref:
            chg = (cur / ref - 1.0) * 100.0
            if (pos_dir > 0 and chg <= -rp + 1e-9) or (pos_dir < 0 and chg >= rp - 1e-9):
                return f"역모멘텀 {rm}분 {chg:+.2f}% (기준 {'-' if pos_dir > 0 else '+'}{rp:g}%)"
    return None


def _cx_loss_check(vid: str, spec: dict, d: int, realized: Optional[float] = None, qty_fixed: Optional[int] = None, px: Optional[float] = None) -> Optional[tuple]:
    """⭐ 2026-10-31: 분산 전략의 당일 손실한도(% 기준). 당일 실현손익 <= -(1회 진입금액 x loss_limit_pct%) 이면 (실현손익, 한도금액), 아니면 None.
    1회 진입금액 = 고정수량 x qty_mult(수량 규칙 _scaled_qty) x 진입할 쪽 ETF 현재가. 값이 없으면(조회 실패) 막지 않는다. realized/qty_fixed/px 를 주면 원장·시세 조회를 건너뛴다(백테스트 재현용)."""
    pct = float(spec.get("loss_limit_pct") or 0)
    if pct <= 0:
        return None
    try:
        if realized is None:
            realized = float(_load_strategy_ledger()["strategies"][vid]["realized"])
        if realized >= 0:
            return None
        if qty_fixed is None:
            qty_fixed = int(get_trade_qty(KOSPI200_SYMBOL if d > 0 else INVERSE_SYMBOL, key=vid))
        if px is None:
            px = _last_prices.get("kospi200" if d > 0 else "inverse")
        q = _scaled_qty(int(qty_fixed), float(spec.get("qty_mult") or 1))
        if not px or q <= 0:
            return None
        lim = float(px) * q * pct / 100.0
        return (realized, lim) if realized <= -lim else None
    except Exception as e:
        logger.warning(f"[분산] 손실한도 판정 실패(무시): {e}")
        return None


_cx_loss_logged: set = set()


def _cx_loss_block(vid: str, spec: dict, d: int, tag: str, name: str, today_str: str) -> bool:
    """분산 전략의 % 손실한도에 걸리면 True(신규 진입 중지). 로그·경고·알림은 하루 1회만 낸다(매분 반복 방지)."""
    hit = _cx_loss_check(vid, spec, d)
    if not hit:
        return False
    pct = float(spec.get("loss_limit_pct") or 0)
    msg = f"{name} 당일 손실 -{pct:g}% 도달({hit[0]:,.0f}원 ≤ -{hit[1]:,.0f}원) - 신규 진입 중지(청산만 허용)"
    _set_warning("losspct:" + vid, msg)
    if (today_str, vid) not in _cx_loss_logged:
        _cx_loss_logged.clear() if len(_cx_loss_logged) > 200 else None
        _cx_loss_logged.add((today_str, vid))
        logger.warning(f"{tag} {msg}")
        notify_alert("warning", msg)
    return True


def _pcf_signal(points: list, t_sec: int, interval_min: int, spec: dict, gap_hold_sec: int = None) -> dict:
    """⭐ 2026-11-20 개인 반대매매: 상관 필터(지수 vs 개인 누적 순매수, 최근 corr_window분 1분 격자 피어슨) 통과 시 개인 sig_window분 증감의 반대 방향.
    상관 > corr_max → 무신호(d=None): 신규 진입·반대 전환 없이 기존 포지션 유지. 개인 증가 → 인버스(-1) / 감소 → KODEX200(+1) / 0 → 무신호."""
    res = {"d": None, "mult": 1, "why": "", "gap": False, "corr": None}
    W = max(int(spec.get("sig_window") or 30), 1)
    CW = max(int(spec.get("corr_window") or 30), 3)
    cmax = float(spec.get("corr_max") or 0.0)
    mom_on = bool(spec.get("mom_match"))                              # ⭐ 2026-11-20: 지수 모멘텀 일치
    MW = max(int(spec.get("mom_window") or 0) or W, 1)
    r = _g_gap_and_grid(points, t_sec, max(W, CW, MW if mom_on else 0), V_GAP_HOLD_SEC if gap_hold_sec is None else gap_hold_sec, res)
    if r is None:
        return res
    g, mm = r
    mc = max(mm - CW, 0)
    corr = _s6_corr(g["x"][mc:mm + 1], g["p"][mc:mm + 1])
    res["corr"] = corr
    if corr is None:
        res["why"] = f"개인·지수 상관 계산 불가(직전 {CW}분 표본 부족/변동 없음) - 신규 진입·전환 중지(보유 유지)"
        return res
    if corr > cmax:
        res["why"] = f"개인·지수 상관 {corr:+.2f} > {cmax:g}(동행) - 신규 진입·반대 전환 중지(보유 유지)"
        return res
    dp = g["p"][mm] - g["p"][max(mm - W, 0)]
    txt = f"개인·지수 상관 {corr:+.2f} ≤ {cmax:g}(필터 해소), 개인 {W}분 순매수 증감 {dp:+,.0f}"
    if dp == 0:
        res["why"] = f"{txt} → 변화 없음 - 무신호"
        return res
    d0 = -1 if dp > 0 else 1
    if mom_on:      # 지수 직전 MW분 등락 부호가 개인 반대 방향과 같을 때만(0 이거나 다르면 무신호 = 보유 유지)
        dx = g["x"][mm] - g["x"][max(mm - MW, 0)]
        mom = 0 if dx == 0 else (1 if dx > 0 else -1)
        if mom != d0:
            res["why"] = f"{txt} → 반대 방향 {'인버스' if d0 < 0 else 'KODEX200'}이나 지수 {MW}분 등락 {dx:+.2f}가 같은 방향이 아님(불일치) - 신규 진입·전환 없음(보유 유지)"
            return res
        txt += f", 지수 {MW}분 등락 {dx:+.2f} 일치"
    res["d"] = d0
    res["why"] = f"{txt} → 반대 방향 {'인버스' if d0 < 0 else 'KODEX200'}"
    return res



def _pce_calc(points: list, t_sec: int, W: int, CW: int, spec: dict, mode: str) -> dict:
    """⭐ 2026-11-21 앙상블의 설정 1개(W, CW)의 슬롯 t_sec 신호. d: 개인 반대 방향(+1 KODEX200 / -1 인버스 / None 무신호), corr: 직전 CW분 상관(없으면 None), gap: 표본 공백.
    mode=stop 이면 상관 > corr_max(또는 계산 불가)일 때 무신호. mode=base/prop 이면 상관과 무관하게 개인 증감 방향만 본다(prop 의 비중은 호출 쪽에서 corr 로 정한다)."""
    res = {"d": None, "corr": None, "gap": False}
    tmp: dict = {}
    mom_on = bool(spec.get("mom_match"))
    MW = max(int(spec.get("mom_window") or 0) or int(W), 1)
    r = _g_gap_and_grid(points, t_sec, max(int(W), int(CW), MW if mom_on else 0), V_GAP_HOLD_SEC, tmp)
    if r is None:
        res["gap"] = bool(tmp.get("gap"))
        return res
    g, mm = r
    mc = max(mm - int(CW), 0)
    corr = _s6_corr(g["x"][mc:mm + 1], g["p"][mc:mm + 1])
    res["corr"] = corr
    if mode == "stop" and (corr is None or corr > float(spec.get("corr_max") or 0.0)):
        return res
    dp = g["p"][mm] - g["p"][max(mm - int(W), 0)]
    if dp == 0:
        return res
    d0 = -1 if dp > 0 else 1
    if mom_on:
        dx = g["x"][mm] - g["x"][max(mm - MW, 0)]
        mom = 0 if dx == 0 else (1 if dx > 0 else -1)
        if mom != d0:
            return res
    res["d"] = d0
    return res


def _pce_signal(vid: str, points: list, slot: int, interval_min: int, spec: dict, cfg: dict) -> dict:
    """⭐ 2026-11-21 개인반대 앙상블 신호. 9설정(W x L)의 포지션을 그날 09:50 슬롯부터 slot 까지 다시 계산(상태 파일 없음)하고 순노출 E = 평균(포지션 x 비중)을 낸다.
    반환: d(순노출 부호, 0이면 None) / mult(|E|, 최대 1) / flat(순노출 0) / gap(9설정 모두 이번 슬롯 표본 공백) / why / pce_exp(E)."""
    res = {"d": None, "mult": 1, "why": "", "gap": False, "flat": False, "pce_exp": 0.0}
    mode = spec.get("pce_mode") or "base"
    gw = [int(x) for x in (spec.get("grid_w") or (30, 45, 60))]
    gl = [int(x) for x in (spec.get("grid_l") or (20, 30, 45))]
    first = _cfg_first_eval(cfg, vid, spec["first_eval"])
    slots = [s for s in _v_slots(vid, interval_min, first) if s <= slot]
    exps, cnt, n_gap_now = [], {1: 0, -1: 0, 0: 0}, 0
    hold_s = max(int(spec.get("hold_min") or 0), 0) * 60      # ⭐ 2026-11-22: 설정별 최소 보유 - 진입 슬롯부터 hold_min 분 안에는 그 설정의 반대 신호 전환 보류(리포트 _pc_sim 과 같은 규칙)
    for W in gw:
        for L in gl:
            pos, w, ent_s = 0, 0.0, None
            for s in slots:
                r = _pce_calc(points, s, W, L, spec, mode)
                if r["gap"]:
                    if s == slot:
                        n_gap_now += 1
                    continue
                d0 = r["d"]
                if d0 is None or d0 == pos:
                    continue                  # 무신호/같은 방향 = 직전 포지션과 비중 유지
                if hold_s > 0 and pos != 0 and ent_s is not None and s - ent_s < hold_s:
                    continue                  # 최소 보유 중 = 반대 신호 전환 보류(직전 포지션·비중 유지)
                pos, ent_s = d0, s
                if mode == "prop":
                    c = r["corr"]
                    w = 0.0 if c is None else min(max(-float(c), 0.0), 1.0)
                else:
                    w = 1.0
            exps.append(pos * w)
            cnt[pos] += 1
    n = len(exps)
    if n == 0:
        res["why"] = "앙상블 설정이 비어 있음"
        return res
    if n_gap_now >= n:
        res["gap"] = True
        res["why"] = f"앙상블 {n}설정 모두 이번 슬롯 표본 공백 - 신호 보류"
        return res
    E = sum(exps) / n
    res["pce_exp"] = E
    res["why"] = f"앙상블({mode}) {n}설정: KODEX200 {cnt[1]} / 인버스 {cnt[-1]} / 무포지션 {cnt[0]}, 순노출 {E:+.3f}" + (f" (설정별 최소 보유 {hold_s // 60}분)" if hold_s > 0 else "") + (f" (이번 슬롯 공백 {n_gap_now}설정은 직전 포지션 유지)" if n_gap_now else "")
    if abs(E) < 1e-9:
        res["flat"] = True
    else:
        res["d"] = 1 if E > 0 else -1
        res["mult"] = min(abs(E), 1.0)
    return res


def _ramp_set(vid: str, idx: int, field: int, val) -> None:
    """⭐ 2026-11-22 분할 진입 단계(시각/비중) 하나를 바꾼다(튜닝 세터). 튜플 전체를 새로 만들어 넣는다."""
    d = globals()["V_VARIANTS_" + vid]
    cur = [list(x) for x in d["ramp"]]
    cur[idx][field] = val
    d["ramp"] = tuple((str(t), float(f)) for t, f in cur)


def _cn_ramp_overlay(vid: str, spec: dict, sig: dict, slot: int, today_str: str, tag: str) -> dict:
    """⭐ 2026-11-22 시작시각 3분할 진입. spec["ramp"] = ((시각, 비중), ...). 방향 신호가 있을 때만 손댄다(청산 신호는 그대로).
    첫 시각 전: 신규 진입 보류(d=None). 이후: 신호 수량 배수 x 현재 비중 으로 목표 수량을 정해 진입하고, 같은 방향 보유 중이면 비중이 오를 때 부족분을 추가 매수한다(_pce_apply_qty/_pce_rebalance 재사용).
    전량 시각 + CN_RAMP_CATCHUP_SEC 이후에는 수량 조절을 하지 않는다(그 뒤 평소 규칙)."""
    ramp = spec.get("ramp")
    if not ramp or not spec.get("ramp_on", True) or sig.get("gap") or sig.get("flat") or sig.get("d") is None:
        return sig
    try:
        shift = _open_shift_sec(today_str)
        steps = sorted((_secs(t) + shift, float(f)) for t, f in ramp)
        frac = 0.0
        for ts, f in steps:
            if slot >= ts:
                frac = f
        full_ts = steps[-1][0]
        if frac <= 0.0:
            return dict(sig, d=None, why=f"{sig.get('why') or ''} → 분할진입 대기({_b8b_hms(steps[0][0])} 이전, 신규 진입 보류)")
        if frac >= 1.0 - 1e-9 and slot > full_ts + CN_RAMP_CATCHUP_SEC:
            return sig
        base_mult = 1.0 if sig.get("mult") is None else float(sig.get("mult"))
        out = _pce_apply_qty(vid, dict(sig, mult=base_mult * frac))
        logger.info(f"{tag} 분할진입 비중 {frac:.2f}")
        return out
    except Exception as e:
        logger.warning(f"{tag} 분할진입 계산 실패(이번 평가는 분할 없이 진행): {e}")
        return sig


def _pce_apply_qty(vid: str, sig: dict) -> dict:
    """⭐ 2026-11-21 순노출 → 목표 수량. 목표 = round(고정수량 x |E|). 0주면 무보유(flat)로 바꾸고, 아니면 mult 를 목표/고정수량으로 맞춰 진입 수량이 목표와 같게 한다. sig 에 pce_tq / pce_base 를 싣는다."""
    try:
        if sig.get("gap") or sig.get("flat") or sig.get("d") is None:
            return sig
        d = int(sig["d"])
        base = int(get_trade_qty(KOSPI200_SYMBOL if d > 0 else INVERSE_SYMBOL, key=vid))
        if base <= 0:
            return sig                         # 고정수량 0 이하 = 진입 쪽에서 경고하고 건너뜀(수량 조절은 하지 않음)
        tq = int(base * float(sig.get("mult") or 0) + 0.5 + 1e-9)
        if tq <= 0:
            return dict(sig, d=None, flat=True, mult=1, why=f"{sig.get('why') or ''} → 목표 수량 0주(고정수량 {base}주 x {float(sig.get('mult') or 0):.3f}) - 무보유")
        return dict(sig, mult=tq / base, pce_tq=tq, pce_base=base, why=f"{sig.get('why') or ''} → 목표 {tq}주(고정수량 {base}주)")
    except Exception as e:
        logger.warning(f"[앙상블] 목표 수량 계산 실패(이번 평가는 수량 조절 없이 진행): {e}")
        return sig


def _pce_rebalance(kis, vid: str, spec: dict, cur_dir: int, tq: int, base: int, tag: str, name: str, today_str: str, lossx: bool, slot: int) -> Optional[str]:
    """⭐ 2026-11-21 같은 방향 보유 중 목표 수량(tq)과 원장 보유 수량 차이가 임계(max(1주, 고정수량 x rebal_min_frac)) 이상이면 부분 청산/추가 매수로 맞춘다.
    추가 매수는 일 손실한도에 걸리면 하지 않는다(축소는 허용). 반환: 슬롯 결과 문자열(조절 없으면 None). 예외는 흡수한다(다음 평가에서 다시 본다)."""
    try:
        sym_key = "kospi200" if _mx(vid, cur_dir) > 0 else "inverse"      # ⭐ 2026-12-06: 거울매매면 실제 보유 종목은 반대
        have = int(_load_strategy_ledger()["strategies"][vid][sym_key]["qty"])
        diff = int(tq) - have
        thr = max(1, int(math.ceil(float(base) * float(spec.get("rebal_min_frac") or 0.0) - 1e-9)))
        if abs(diff) < thr:
            return None
        if diff > 0:                              # 추가 매수 전 손실한도 점검(축소/청산은 항상 허용)
            if lossx and _cx_loss_block(vid, spec, cur_dir, tag, name, today_str):
                return "rebal_up_blocked_loss"
            _lim = _loss_limit(vid)
            if _lim > 0 and _strategy_pnl(_load_strategy_ledger(), vid) <= -_lim:
                logger.warning(f"{tag} 당일 손실 한도 도달 - 비중 확대(추가 매수) 건너뜀")
                return "rebal_up_blocked_loss"
            if _total_loss_hit():
                return "rebal_up_blocked_total"
        if not _virt_on() and not get_trading_enabled():
            logger.info(f"{tag} 자동매매 중지 상태 - 수량 조절 건너뜀")
            return None
        if not _virt_on() and (_settle_pending_orders(kis) or not _ledger_reconcile(kis)):
            logger.info(f"{tag} 미확정 주문/원장 대조 문제 - 수량 조절을 다음 평가로 미룸")
            return None
        have = int(_load_strategy_ledger()["strategies"][vid][sym_key]["qty"])      # 정산 후 다시 읽는다
        diff = int(tq) - have
        if abs(diff) < thr:
            return None
        _v_mark_done(vid, slot, "in_progress")                                         # write-ahead: 주문 중 중단돼도 같은 슬롯 중복 주문 방지
        etf = "KODEX200" if cur_dir > 0 else "인버스"
        if diff < 0:
            logger.info(f"{tag} 순노출 변화 - {etf} {have}주 → {tq}주 비중 축소(부분 청산 {-diff}주)")
            ok = _b8b_close(kis, _mx(vid, cur_dir), "비중축소", key=vid, part_qty=-diff)
            res = f"rebal_down:{have}->{tq}" if ok else "rebal_down_unconfirmed"
        else:
            logger.info(f"{tag} 순노출 변화 - {etf} {have}주 → {tq}주 비중 확대(추가 매수 {diff}주)")
            ok = _b8b_open(kis, cur_dir, "비중확대", key=vid, qty_mult=diff / float(base))
            res = f"rebal_up:{have}->{tq}" if ok else "rebal_up_failed"
        _push_strategy_summary()
        return res
    except Exception as e:
        logger.warning(f"{tag} 수량 조절 실패(다음 평가에서 다시 판단): {e}")
        return "rebal_error"


def _g_signal(vid: str, points: list, slot: int, eval_ts: int, interval: int, cfg: dict, today_str: str) -> dict:
    """전략 종류(V_VARIANTS[vid]["kind"])별 신호. 반환 dict 는 d / mult(기본 1) / why / gap 을 가진다."""
    spec = V_VARIANTS[vid]
    kind = spec["kind"]
    if kind == "v":
        return _v_signal(points, slot, interval_min=interval)
    if kind == "c3":
        return _c3_signal(points, slot, spec, today_str)
    if kind == "cn":
        spec = _c7_re_inject(vid, spec, cfg, today_str)            # ⭐ 2026-11-14: C7 재진입 재확인
        _mal = spec.get("min_agree_after_loss")
        if _mal and _cn_lost_today(vid):          # 손실 후 강화: 당일 실현손익 < 0 이면 필요 표수를 올린다(청산은 기존대로 합의 소멸 시 즉시)
            spec = dict(spec, min_agree=max(int(_mal), int(spec.get("min_agree", 2))))     # ⭐ 2026-10-30: 손실 후 표 수를 기본 표 수보다 낮게 설정해도 "강화"가 완화로 바뀌지 않게 큰 값을 쓴다
        return _cn_signal(points, slot, spec, today_str)
    if kind == "s4":
        sig = _s4_signal(points, eval_ts, interval_min=interval, window_min=int(cfg.get(f"{vid}_window_min", spec["window"]) or spec["window"]),
                         threshold=float(cfg.get(f"{vid}_threshold", spec["threshold"]) or spec["threshold"]), open_shift_sec=_open_shift_sec(today_str),
                         personal_rev=spec.get("personal_rev", True))
        sig.setdefault("mult", 1)
        return sig
    if kind == "a11":
        return _a11_signal(points, slot, interval)
    if kind == "s6":
        return _s6_signal(points, slot, interval, int(cfg.get(f"{vid}_window_min", spec["window"]) or spec["window"]),
                          float(cfg.get(f"{vid}_threshold", spec["threshold"]) or spec["threshold"]))
    if kind == "pcf":
        return _pcf_signal(points, slot, interval, spec)
    if kind == "pce":                 # ⭐ 2026-11-21: 개인반대 앙상블(pce/pcs/pcw)
        return _pce_signal(vid, points, slot, interval, spec, cfg)
    if kind == "a2":
        return _a2_signal(points, slot, interval)
    if kind == "a4":
        return _a4_signal(points, slot, interval)
    if kind == "a7b":
        return _a7b_signal(points, slot, _g_get_beta(today_str, interval), interval)
    if kind == "a8":
        sig = _a8_signal(points, slot, _g_get_beta(today_str, interval), interval_min=interval, p_sign=spec["p_sign"])
        sig.setdefault("mult", 1)
        return sig
    return {"d": None, "mult": 1, "why": f"알 수 없는 종류 {kind}", "gap": False}


def _v_eff_spec(vid: str, cfg: dict) -> dict:
    """⭐ 2026-11-14: 전략 규칙 + 대시보드 동적 설정. C7 은 c7_reentry.filter_on 이면 분산7 청산 필터(고점/저점 이격·역모멘텀)와 필터 청산 후 재진입 대기를 켠다."""
    spec = V_VARIANTS[vid]
    if vid == "c7":
        rc = _c7_re_cfg(cfg)
        if rc["filter_on"]:
            spec = dict(spec, cx=True, peak_dd_pct=_CX_RULES["peak_dd_pct"], rev_mom_pct=_CX_RULES["rev_mom_pct"], rev_mom_min=_CX_RULES["rev_mom_min"],
                        cooldown_min=int(rc["filter_cool_min"]), loss_limit_pct=0.0, qty_mult=1.0)
    return spec


def _c7_re_inject(vid: str, spec: dict, cfg: dict, today_str: str) -> dict:
    """⭐ 2026-11-14: C7 재진입 '재확인' - 합의 소멸 청산 직후 같은 방향 재진입은 reconfirm_min 분 연속 확인(신호 계산이 spec 의 re_dir/re_confirm 을 읽는다)."""
    if vid != "c7":
        return spec
    rc = _c7_re_cfg(cfg)
    if rc["after_exit"] != "reconfirm":
        return spec
    st = _v_states.get(vid) or {}
    le = st.get("last_exit")
    if st.get("date") == today_str and isinstance(le, dict) and le.get("dir"):
        return dict(spec, re_dir=int(le["dir"]), re_confirm=int(rc["reconfirm_min"]))
    return spec


def _swv_reduce(kis, vid: str, cur_dir: int, mult: float, tag: str) -> bool:
    """⭐ 2026-11-14: SW 09:50 전환형 C7 레그의 10:00 비중 축소 - 풀 비중(x2)으로 들고 있던 수량을 목표 배수(x1)에 맞춰 부분 청산한다.
    목표 수량 = 이 전략의 수량 설정값 x mult(_scaled_qty). 이미 목표 이하면 아무것도 하지 않고 True. 체결 미확정이면 False(다음 평가에서 재시도)."""
    try:
        _a_dir = _mx(vid, cur_dir)                                          # ⭐ 2026-12-06: 거울매매면 실제 보유 종목은 반대
        sym_key = "kospi200" if _a_dir > 0 else "inverse"
        symbol = KOSPI200_SYMBOL if _a_dir > 0 else INVERSE_SYMBOL
        have = int(_load_strategy_ledger()["strategies"][vid][sym_key]["qty"])
        base = int(get_trade_qty(symbol, key=vid))
        target = _scaled_qty(base, float(mult)) if base > 0 else have
        sell = have - max(int(target), 1)
        if sell <= 0:
            return True
        if not _virt_on() and not get_trading_enabled():
            logger.info(f"{tag} 자동매매 중지 상태 - 비중 축소 건너뜀")
            return False
        if not _virt_on() and (_settle_pending_orders(kis) or not _ledger_reconcile(kis)):
            logger.info(f"{tag} 미확정 주문/원장 대조 문제 - 비중 축소를 다음 평가로 미룸")
            return False
        logger.info(f"{tag} 10시 전환: {'KODEX200' if cur_dir > 0 else '인버스'} {have}주 → {have - sell}주로 비중 축소(부분 청산 {sell}주)")
        return bool(_b8b_close(kis, _mx(vid, cur_dir), "비중축소", key=vid, part_qty=sell))
    except Exception as e:
        logger.warning(f"{tag} 비중 축소 실패(다음 평가에서 재시도): {e}")
        return False


def _v_slots(vid: str, interval_min: int = None, first_eval: str = None) -> list:
    """평가 시각(초): 첫 평가(기본: 전략별 first_eval)부터 interval_min분마다 전략별 마지막 평가(last_eval) 이하까지."""
    interval_min = V_VARIANTS[vid]["interval"] if interval_min is None else interval_min
    slots, t = [], _secs(first_eval or V_VARIANTS[vid]["first_eval"]) + _open_shift_sec(datetime.now(KST).date().isoformat())
    last, step = _secs(V_VARIANTS[vid]["last_eval"]), max(int(interval_min), 1) * 60
    while t <= last:
        slots.append(t)
        t += step
    return slots


def _v_load_state(vid: str, today_str: str) -> dict:
    cur = _v_states[vid]
    if cur.get("date") == today_str:
        return cur
    if V_VARIANTS[vid].get("cx") or V_VARIANTS[vid].get("kind") in ("pcf", "pce"):
        _set_warning("losspct:" + vid, None)       # 새 날: 전날 손실한도 경고 해제
    st = {"date": today_str, "done": {}, "entry": None, "cool": None, "last_exit": None, "block": None, "reduced": False}      # ⭐ 2026-10-31: entry(분산 전략의 진입 방향·표본 시각) / cool(필터 청산 후 재진입 대기)
    try:
        if os.path.exists(V_STATE_FILES[vid]):
            with open(V_STATE_FILES[vid], "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("done"), dict):
                st["done"] = raw["done"]
                if isinstance(raw.get("entry"), dict):
                    st["entry"] = raw["entry"]
                if isinstance(raw.get("cool"), dict):
                    st["cool"] = raw["cool"]
                for _sk in ("last_exit", "block"):                       # ⭐ 2026-11-14: C7 재진입 선택 / SW 비중 축소 상태
                    if isinstance(raw.get(_sk), dict):
                        st[_sk] = raw[_sk]
                if raw.get("reduced") is True:
                    st["reduced"] = True
                _stuck = [k for k, v in st["done"].items() if v == "in_progress"]
                if _stuck:
                    logger.error(f"[{STRATEGY_NAME[vid]}] 이전 실행이 주문 처리 중 중단된 슬롯 {_stuck} - 중복 방지로 재처리하지 않음. 계좌/원장 수동 확인 필요")
                    notify_alert("error", f"{STRATEGY_NAME[vid]} 슬롯 {_stuck} 처리 중 중단됨 - 계좌/원장 확인 필요")
    except Exception as e:
        logger.warning(f"[{STRATEGY_NAME[vid]}] 상태 복원 실패(빈 상태로 시작): {e}")
    _v_states[vid] = st
    return st


def _v_save_state(vid: str) -> None:
    try:
        _atomic_write_json(V_STATE_FILES[vid], _v_states[vid], fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[{STRATEGY_NAME[vid]}] 상태 저장 실패(무시): {e}")


def _v_mark_done(vid: str, slot_sec: int, result: str, save: bool = True) -> None:
    _v_states[vid]["done"][_b8b_hms(slot_sec)] = result
    if save:
        _v_save_state(vid)


def _v_tick_impl(kis, vid: str) -> None:
    """메인 루프(2초 간격)에서 호출. 평가 시각이 되면 1분 표본 이력으로 V 신호를 계산하고 매매한다.
    각 평가 시각은 하루 한 번만 처리하고({vid}_state.json), 평가 시각 이후 V_SLOT_LAG_SEC 안에 표본이 없으면 건너뛴다.
    H9(vh9): 보유 중 반대 신호 → 청산만(다음 평가에서 신호가 있으면 재진입) / H11(vh11): 반대 신호 → 청산 후 즉시 반대 진입."""
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    now_sec = _secs(now.strftime("%H:%M:%S"))
    today_str = now.date().isoformat()
    state = _v_load_state(vid, today_str)
    cfg = get_strategy_settings()
    spec = _v_eff_spec(vid, cfg)                  # ⭐ 2026-11-14: C7 은 대시보드 재진입 설정(필터 청산)을 반영
    h9 = spec["h9"]
    interval = int(cfg.get(f"{vid}_interval_min", spec["interval"]) or spec["interval"])
    due = [s for s in _v_slots(vid, interval, _cfg_first_eval(cfg, vid, spec["first_eval"])) if s <= now_sec and _b8b_hms(s) not in state["done"]]
    if not due:
        return
    if _market_halted():
        return
    if time.time() < _v_retry_after[vid]:
        return
    name = STRATEGY_NAME[vid]
    stale = [s for s in due if _halt_late_sec(s, now_sec) > V_SLOT_LAG_SEC + 60]
    if stale:
        for s_ in stale:
            _v_mark_done(vid, s_, "missed", save=False)
        _v_mark_done(vid, stale[-1], "missed")
        logger.warning(f"[{name}] 평가 시각 {len(stale)}건({_b8b_hms(stale[0])}~{_b8b_hms(stale[-1])})을 지나 건너뜀")
        return
    slot = due[0]

    points = _load_similarity_history(today_str).get("points") or []
    eval_ts = None
    for pt in points:
        try:
            ts = _secs(pt["t"])
        except Exception:
            continue
        if ts >= slot and (eval_ts is None or ts < eval_ts):
            eval_ts = ts
    if eval_ts is None or eval_ts - slot > V_SLOT_LAG_SEC:
        if _halt_late_sec(slot, now_sec) > V_SLOT_LAG_SEC:
            logger.warning(f"[{name}] {_b8b_hms(slot)} 평가용 표본이 없음(공백) - 이번 평가 건너뜀")
            _v_mark_done(vid, slot, "no_sample")
        return

    ep = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) == eval_ts), {})
    for sk, fk in (("kospi200", "k200"), ("inverse", "inv")):
        if ep.get(fk):
            _last_prices[sk] = float(ep[fk])

    sig = _g_signal(vid, points, slot, eval_ts, interval, cfg, today_str)
    tag = f"[{name}] {_b8b_hms(slot)}(표본 {_b8b_hms(eval_ts)})"
    cx = bool(spec.get("cx"))
    lossx = cx or (spec.get("kind") in ("pcf", "pce") and bool(spec.get("loss_on")))      # ⭐ 2026-11-20: 개인반대(pcf)는 손실한도 on/off 로 같은 % 한도 점검을 쓴다
    if cx:                                 # ⭐ 2026-10-31: 분산 전략 - 보유 중 매분 청산 필터(고점/저점 이격, 역모멘텀)를 합의 신호보다 먼저 본다
        _cxd = _b8b_position_dir(_load_strategy_ledger(), vid)
        if _cxd == 0:
            state["entry"] = None
        else:
            _ent = state.get("entry")
            if not isinstance(_ent, dict) or _ent.get("dir") != _cxd:
                _ent = state["entry"] = {"dir": _cxd, "ts": eval_ts}
                logger.warning(f"{tag} 보유 중인데 진입 기록이 없음(재시작/수동 변경?) - 지금 표본부터 고점·저점을 추적")
                _v_save_state(vid)
            _why = _cx_exit_reason(points, eval_ts, _cxd, int(_ent.get("ts") or eval_ts), spec)
            if _why:
                logger.info(f"{tag} 청산 필터: {_why}")
                if sig.get("d") == -_cxd and not sig.get("flat"):          # 청산 시점에 반대 방향 합의가 이미 확정이면 같은 평가에서 갈아탄다(백테스트와 동일)
                    sig = dict(sig, cx_exit=_why, why=f"{sig.get('why') or ''} | 청산 필터: {_why}")
                else:
                    sig = {"d": None, "flat": True, "mult": 1, "gap": False, "cx_exit": _why,
                           "why": f"{sig.get('why') or ''} | 청산 필터: {_why}"}
    if sig["gap"]:
        logger.warning(f"{tag} {sig['why']}")
        _set_warning(f"{vid}_gap", f"{name}: {sig['why']}")
        _v_mark_done(vid, slot, "gap_hold")
        return
    logger.info(f"{tag} {sig['why']}" if sig["why"] else f"{tag} 무신호")

    if spec.get("ramp"):                   # ⭐ 2026-11-22: 시작시각 3분할 진입(cc1)
        sig = _cn_ramp_overlay(vid, spec, sig, slot, today_str, tag)
    if spec.get("kind") == "pce":          # ⭐ 2026-11-21: 앙상블 순노출 → 목표 수량(0주면 무보유, 아니면 진입 수량 = 목표)
        sig = _pce_apply_qty(vid, sig)
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, vid)
    close_only = h9                        # H9 청산 / X 방어 청산: 청산만 하고 같은 평가에서는 재진입하지 않는다
    if spec.get("xf"):                     # ⭐ 2026-10-25: X 확인 필터(차단/방어/증폭/통합)
        sig = _xf_overlay(spec["xf"], sig, points, slot, interval, cur_dir)
        if sig.get("xf_nodata"):
            logger.warning(f"{tag} {sig.get('xf_why')}")
            _set_warning(f"{vid}_xf", f"{name}: X 자료 없음({', '.join(sig['xf_nodata'])}) - 필터를 중립으로 처리 중(수집 확인 필요)")
        else:
            logger.info(f"{tag} {sig.get('xf_why')}")
            _set_warning(f"{vid}_xf", None)          # 자료가 돌아오면 경고 해제
        if sig.get("flat"):
            if cur_dir == 0:
                _v_mark_done(vid, slot, "hold:None")
                return
            close_only = True
    if sig.get("flat") and not spec.get("xf"):      # ⭐ 2026-10-29: 합의 전략(c3) - 합의가 깨지면 청산만 하고 재진입은 다음 평가에서
        if cur_dir == 0:
            if cx and state.get("cool"):
                state["cool"] = None        # ⭐ 2026-10-31: 합의가 사라졌으면 재진입 대기도 해제(백테스트와 동일)
            _v_mark_done(vid, slot, "hold:None")
            return
        if not sig.get("cx_exit"):             # ⭐ 2026-11-11: 진입 후 최소 보유(위험관리) - 합의 소멸 청산만 보류(필터 청산/한도/익절/전량청산은 해당 없음)
            _mh = _risk_minhold_remaining(vid)
            if _mh > 0:
                logger.info(f"{tag} 합의 소멸이지만 진입 후 최소 보유 {int(_mh // 60)}분 {int(_mh % 60)}초 남음 - 청산 보류(보유 유지)")
                _v_mark_done(vid, slot, "minhold_hold")
                return
        close_only = True
    d = sig["d"]
    mult = 1.0 if sig.get("mult") is None else float(sig.get("mult"))
    if sig.get("flat"):
        d = -cur_dir                       # 보유 방향의 반대 = 청산만 수행하는 경로로 보낸다
    if d is None or d == cur_dir:
        if d is not None:
            logger.info(f"{tag} 같은 방향 신호 - 포지션 유지(수량 조정 없음)")
        _pce_res = None
        if d is not None and cur_dir != 0 and sig.get("pce_tq") is not None:      # ⭐ 2026-11-21: 앙상블 - 같은 방향이어도 순노출이 바뀌면 수량을 맞춘다
            _pce_res = _pce_rebalance(kis, vid, spec, cur_dir, int(sig["pce_tq"]), int(sig["pce_base"]), tag, name, today_str, lossx, slot)
        if cur_dir != 0 and sig.get("reduce_mult") is not None and not state.get("reduced"):       # ⭐ 2026-11-14: SW 09:50 전환형 - 10시 판정 뒤 풀 비중 → 절반 부분 청산
            if _swv_reduce(kis, vid, cur_dir, float(sig["reduce_mult"]), tag):
                state["reduced"] = True
        _v_mark_done(vid, slot, f"xf_block:{sig['xf_block']}" if sig.get("xf_block") else (_pce_res or f"hold:{d}"))      # X 차단은 상태 파일에서 \"신호 없음\"과 구분한다
        return

    _mhm = int(spec.get("min_hold_min") or 0) if spec.get("kind") == "pcf" else 0
    if _mhm > 0 and cur_dir != 0 and d == -cur_dir and not sig.get("flat"):      # ⭐ 2026-11-20: 개인반대 최소 보유 - 진입 슬롯부터 min_hold_min 분 안에는 반대 신호 갈아타기 보류
        _ent = state.get("entry")
        if isinstance(_ent, dict) and int(_ent.get("dir") or 0) == cur_dir and _ent.get("slot") is not None and slot - int(_ent["slot"]) < _mhm * 60:
            _left = int(_ent["slot"]) + _mhm * 60 - slot
            logger.info(f"{tag} 반대 신호지만 최소 보유 {_mhm}분 중(남은 {_left // 60}분) - 보유 유지")
            _v_mark_done(vid, slot, f"minhold_hold:{d}")
            return
    if vid == "c7" and cur_dir == 0 and not sig.get("flat"):        # ⭐ 2026-11-14: C7 재진입 '당일 금지' - 합의 소멸 청산한 방향은 오늘 다시 진입하지 않는다(반대 방향은 허용)
        _blk = state.get("block")
        if isinstance(_blk, dict) and d == int(_blk.get("dir") or 0) and _c7_re_cfg(cfg)["after_exit"] == "block_day":
            logger.info(f"{tag} C7 재진입 당일 금지 - {'KODEX200' if d > 0 else '인버스'} 진입 보류(합의 소멸 청산 방향)")
            _v_mark_done(vid, slot, f"reentry_block:{d}")
            return
    if cx and cur_dir == 0 and not sig.get("flat"):          # ⭐ 2026-10-31: 필터 청산 후 재진입 대기(cooldown_min). 합의 신호가 같은 방향이어도 대기 시간이 지나야 다시 진입한다
        _cool = state.get("cool")
        if isinstance(_cool, dict):
            if d == int(_cool.get("dir") or 0) and eval_ts < int(_cool.get("until") or 0):
                logger.info(f"{tag} 필터 청산 후 재진입 대기 중({_b8b_hms(int(_cool['until']))}까지) - {'KODEX200' if d > 0 else '인버스'} 진입 보류")
                _v_mark_done(vid, slot, f"cooldown:{d}")
                return
            state["cool"] = None            # 대기 시간이 지났거나 반대 방향 합의 - 대기 해제
    if lossx and cur_dir == 0 and not sig.get("flat") and _cx_loss_block(vid, spec, d, tag, name, today_str):
        _v_mark_done(vid, slot, "entry_blocked_loss_limit")       # 보유가 없으면 미확정 주문 정산·원장 대조(KIS 호출)를 매분 반복하지 않고 바로 건너뛴다
        return
    if not _virt_on() and not get_trading_enabled():
        if not (sig.get("cx_exit") and cur_dir != 0):
            logger.info(f"{tag} 자동매매 중지 상태 - 신호는 감지됐으나 매매 건너뜀")
            _v_mark_done(vid, slot, f"trading_off:{d}")
            return
        close_only = True      # 중지 중: 청산 필터에 걸린 보유만 청산하고 반대 진입은 하지 않는다
    pending_n = 0 if _virt_on() else _settle_pending_orders(kis)
    if not _virt_on() and (pending_n or not _ledger_reconcile(kis)):
        _v_retry_after[vid] = time.time() + 10
        if _halt_late_sec(slot, now_sec) > V_SLOT_LAG_SEC:
            logger.warning(f"{tag} {'미확정 주문 대기' if pending_n else '원장 대조 실패/불일치'}가 계속돼 이번 평가 건너뜀")
            _v_mark_done(vid, slot, "blocked")
        return

    # 미확정 주문 정산·원장 대조 후 최신 원장으로 현재 포지션을 다시 판정한다(방금 체결 확정된 수량을 모르고 중복 진입하는 것 방지).
    ledger = _load_strategy_ledger()
    cur_dir = _b8b_position_dir(ledger, vid)
    if sig.get("flat") and cur_dir == 0:
        logger.info(f"{tag} 정산 후 보유 없음 - X 방어 청산 불필요")
        _v_mark_done(vid, slot, "hold:None")
        return
    if sig.get("flat"):
        d = -cur_dir
    if d == cur_dir:
        logger.info(f"{tag} 정산 후 같은 방향 보유 확인 - 포지션 유지")
        _v_mark_done(vid, slot, f"hold:{d}")
        return

    # write-ahead: 주문 전에 슬롯을 처리중으로 기록(체결 대기 중 프로세스가 죽어도 중복 진입 방지)
    _v_mark_done(vid, slot, "in_progress")
    if cur_dir != 0:
        logger.info(f"{tag} 반대 신호 - {'KODEX200' if cur_dir > 0 else '인버스'} 청산" + ((" (X 방어: 청산만)" if sig.get("flat") else " (H9: 청산만, 재진입은 다음 평가)") if close_only else ""))
        if not _b8b_close(kis, _mx(vid, cur_dir), "필터청산" if sig.get("cx_exit") else "반대신호청산", key=vid):
            logger.warning(f"{tag} 청산 체결 미확인 - 반대 진입은 하지 않음(다음 평가에서 재판단)")
            _v_mark_done(vid, slot, "close_unconfirmed")
            _push_strategy_summary()
            return
        if cx:
            state["entry"] = None
            if sig.get("cx_exit"):
                state["cool"] = {"until": int(eval_ts) + int(spec.get("cooldown_min") or 0) * 60, "dir": int(cur_dir), "reason": sig["cx_exit"]}
        if vid == "c7" and sig.get("flat") and not sig.get("cx_exit"):       # ⭐ 2026-11-14: 합의 소멸 청산 기록(재확인/당일 금지 판단용)
            state["last_exit"] = {"dir": int(cur_dir), "ts": int(eval_ts)}
            if _c7_re_cfg(cfg)["after_exit"] == "block_day":
                state["block"] = {"dir": int(cur_dir)}
        if close_only:
            _v_mark_done(vid, slot, "cx_exit" if sig.get("cx_exit") else ("xf_flat" if sig.get("flat") else f"h9_close:{d}"))
            _push_strategy_summary()
            return

    # 신규 진입(보유 없음, 또는 H11 의 갈아타기). 손실한도에 걸리면 청산만 허용한다.
    try:                                    # 주문 전 점검 중 예외가 나도 슬롯이 in_progress 로 고정되지 않게 한다(아직 주문 전)
        allow_entry = True
        _lim = _loss_limit(vid)
        if _lim > 0:
            pnl = _strategy_pnl(_load_strategy_ledger(), vid)
            if pnl <= -_lim:
                allow_entry = False
                logger.warning(f"{tag} 당일 손익 {pnl:,.0f}원 ≤ -{_lim:,}원 - 신규 진입 중지(청산만 허용)")
                _set_warning("loss:" + vid, f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
                if (today_str, vid) not in _loss_alerted:
                    _loss_alerted.add((today_str, vid))
                    notify_alert("warning", f"{name} 당일 손실 한도 도달({pnl:,.0f}원) - 신규 진입 중지")
        if allow_entry and _total_loss_hit():                       # 전체 일일 손실한도(전 전략 합산): 신규 진입 중지(청산만 허용)
            allow_entry = False
        if allow_entry and lossx and _cx_loss_block(vid, spec, d, tag, name, today_str):      # ⭐ 2026-10-31: 분산 전략의 당일 손실한도(% 기준, 가상매매에도 적용) - 갈아타기(청산 후 반대 진입)에서 청산 손실이 한도를 넘긴 경우 포함
            allow_entry = False
        if allow_entry and mult < 1.0 - 1e-9 and XF_CUT_QTY_MODE == "skip":      # ⭐ 2026-10-25: 고정수량이 작아 배수<1 을 못 지키면 진입 건너뜀
            try:
                _fq = int(get_trade_qty(KOSPI200_SYMBOL if d > 0 else INVERSE_SYMBOL, key=vid))
            except Exception:
                _fq = 0
            if _fq > 0 and _scaled_qty(_fq, mult) <= 0:
                logger.info(f"{tag} 고정수량 {_fq}주 x{mult:g} 가 1주 미만 - 진입 건너뜀(XF_CUT_QTY_MODE=skip)")
                _v_mark_done(vid, slot, f"qty_skip:{d}")
                _push_strategy_summary()
                return
    except Exception as _e_gate:
        logger.error(f"{tag} 진입 전 점검 중 오류 - 이번 슬롯 신규 진입 건너뜀: {_e_gate}")
        _v_mark_done(vid, slot, "entry_check_error")
        _push_strategy_summary()
        return
    if allow_entry:
        logger.info(f"{tag} {'KODEX200' if d > 0 else '인버스'} 수기설정 {_safe_trade_qty_desc(d, vid)}주" + (f" x{mult:g}" if abs(mult - 1.0) > 1e-9 else "") + " 진입")
        _opened = _b8b_open(kis, d, "진입" if abs(mult - 1.0) <= 1e-9 else f"진입x{mult:g}", key=vid, qty_mult=mult)
        result = (f"trade:{d}" + (f":x{mult:g}" if abs(mult - 1.0) > 1e-9 else "")) if _opened else "open_failed"
        if _opened and vid == "c7":
            state["last_exit"] = None             # ⭐ 2026-11-14: 재진입했으면 재확인 대상 해제
        if _opened and spec.get("kind") == "pcf":          # ⭐ 2026-11-20: 최소 보유 판정용 진입 슬롯 기록
            state["entry"] = {"dir": int(d), "ts": int(eval_ts), "slot": int(slot)}
        if _opened and cx:                  # ⭐ 2026-10-31: 진입할 때마다 고점·저점 추적을 새로 시작한다
            state["entry"] = {"dir": d, "ts": int(eval_ts)}
            state["cool"] = None
    else:
        result = "entry_blocked_loss_limit"
    _v_mark_done(vid, slot, result)
    _push_strategy_summary()


def _v_tick(kis, vid: str) -> None:
    """V 켜짐=실매매, 꺼짐=가상매매(가상 원장). 실매매 이력이 있으면 가상은 건너뜀."""
    virt = not get_strategy_settings().get(f"{vid}_enabled")
    if virt and _has_real_activity(_load_strategy_ledger(), vid):
        return
    with _virtual_ctx(virt):
        _v_tick_impl(kis, vid)


def _v_tick_guarded(kis, vid: str) -> None:
    """V 처리 중 예외가 나도 다른 전략/루프에 영향이 없게 잡고, 오류 알림이 2초마다 쏟아지지 않게 30초 쉰다."""
    if time.time() - _v_err_ts[vid] < 30:
        return
    try:
        _v_tick(kis, vid)
    except Exception as e:
        _v_err_ts[vid] = time.time()
        logger.error(f"[{STRATEGY_NAME[vid]}] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"{STRATEGY_NAME[vid]} 처리 실패: {e}")


def _make_v_tick_guarded(vid: str):
    def _fn(kis) -> None:
        _v_tick_guarded(kis, vid)
    _fn.__name__ = f"_{vid}_tick_guarded"
    _fn.live_flag = f"{vid}_enabled"      # ⭐ 2026-11-16: 실주문 우선 정렬용(설정의 <키>_enabled 가 켜져 있으면 실주문)
    return _fn


_vh9_tick_guarded = _make_v_tick_guarded(VH9_KEY)
_vh11_tick_guarded = _make_v_tick_guarded(VH11_KEY)
# 2026-10-24 신규 7종(같은 뼈대)
_s4p_tick_guarded = _make_v_tick_guarded(S4P_KEY)
_s6_tick_guarded = _make_v_tick_guarded(S6_KEY)
_a2_tick_guarded = _make_v_tick_guarded(A2_KEY)
_a4_tick_guarded = _make_v_tick_guarded(A4_KEY)
_a7b_tick_guarded = _make_v_tick_guarded(A7B_KEY)
_a8n_tick_guarded = _make_v_tick_guarded(A8N_KEY)
_a8p_tick_guarded = _make_v_tick_guarded(A8P_KEY)
_XF_TICK_FNS = tuple(_make_v_tick_guarded(_xk) for _xk in XF_KEYS)      # 2026-10-25 신규 9종(X 확인 필터 변형 + A11)


# ---------------------------------------------------------------
# ⭐ 2026-12-05 신규: 추가전략(xadd) - 7·12·15·21 검증 프롬프트의 사양이 기본값(옵션 기본 OFF, 대시보드 검증 옵션 xadd).
#   10:00 이후 첫 표본 가격으로 KODEX200 과 인버스를 같은 금액으로 매수(각 1단위) → 각 종목이 기준가(=진입가) 대비 +trigger_pct(기본 2.0%) 이상이면 발동
#   (둘 다면 더 큰 쪽이 수익쪽) → 신호가 나온 표본의 '다음 표본'에서 수익쪽 보유수량의 shift_pct(기본 30%)를 팔고 그 금액으로 반대 종목을 산다(총 노출 유지)
#   → 두 종목 기준가를 체결가로 재설정하고 계속 → close(기본 15:19)에 전량 청산(이월 없음).
#   ⭐ 개별 설정: 인스턴스 = (standalone 1개: 크기 = "xadd" 전략 고정수량) + (keys 로 고른 전략마다 1개: 크기 = 그 전략의 KODEX200 고정수량).
#     인스턴스마다 독립 상태(진입·기준가·이동 횟수)로 돌고, 원장은 "xadd" 한 행에 합산된다(전략별 손익은 로그 [추가전략 …]로 확인).
#     발동 %·이동 %·시작/청산 시각·비중은 대시보드 값이며, 인스턴스가 진입하는 시점에 고정되어 그날 끝까지 바뀌지 않는다.
#   크기: 1단위 = 해당 전략의 KODEX200 고정수량(get_trade_qty). live 는 x scale(권고 1/3~1/2), virtual 은 1배.
#   인버스 수량 = 반올림(KODEX200 수량 x KODEX200 가격 / 인버스 가격). 정수 주식이라 이동·재매수 수량이 반올림되어 백테스트와 수 원 차이가 난다.
#   위험관리(일 손실한도·연속손실·재진입금지)·일괄 익절은 적용하지 않는다(자체 규칙만).
# ---------------------------------------------------------------
XADD_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xadd_state.json")
_xadd_state = {"date": None}
_xadd_retry_after = 0.0
_xadd_err_ts = 0.0


def _xadd_new_state(today_str: str) -> dict:
    return {"date": today_str, "mode": None, "inst": {}}


def _xadd_load_state(today_str: str) -> dict:
    global _xadd_state
    if _xadd_state.get("date") == today_str:
        return _xadd_state
    st = _xadd_new_state(today_str)
    try:
        if os.path.exists(XADD_STATE_FILE):
            with open(XADD_STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw.get("date") == today_str and isinstance(raw.get("inst"), dict):
                if raw.get("mode") in ("virtual", "live"):
                    st["mode"] = raw["mode"]
                for iid, v in raw["inst"].items():
                    if isinstance(v, dict) and v.get("phase") in ("idle", "open", "closed"):
                        st["inst"][iid] = v
    except Exception as e:
        logger.warning(f"[추가전략] 상태 복원 실패(빈 상태로 시작): {e}")
    _xadd_state = st
    return st


def _xadd_save_state() -> None:
    try:
        _atomic_write_json(XADD_STATE_FILE, _xadd_state, fsync=True, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[추가전략] 상태 저장 실패(무시): {e}")


def _xadd_hms(hhmm: str, default: str) -> int:
    try:
        h, m = (int(x) for x in str(hhmm).split(":")[:2])
        return h * 3600 + m * 60
    except Exception:
        return _secs(default + ":00")


def _xadd_params(opt: dict, today_str: str) -> dict:
    """현재 대시보드 값 → 인스턴스 파라미터(초 단위 시각 포함). 개장 순연일은 시작 시각만 뒤로 민다."""
    return {"trigger": float(opt.get("trigger_pct", 2.0)), "shift": float(opt.get("shift_pct", 30.0)) / 100.0,
            "start": _xadd_hms(opt.get("start", "10:00"), "10:00") + _open_shift_sec(today_str),
            "close": _xadd_hms(opt.get("close", "15:19"), "15:19")}


def _xadd_order(kis, side: str, sym_key: str, qty: int, why: str, label: str):
    """시장가 주문 1건 → (확정 여부, 체결수량, 체결가 또는 None). 미확정이면 원장 pending 으로 등록(이후 정산)."""
    name = STRATEGY_NAME[XADD_KEY]
    tag = f"[{name}:{label}]"
    symbol = KOSPI200_SYMBOL if sym_key == "kospi200" else INVERSE_SYMBOL
    ledger = _load_strategy_ledger()
    if side == "sell":
        qty = min(int(qty), int(ledger["strategies"][XADD_KEY][sym_key]["qty"]))
        if qty > 0:
            qty, need = _sell_guard(kis, XADD_KEY, sym_key, symbol, qty)
            if qty <= 0:
                return (need <= 0), 0, None
            ledger = _load_strategy_ledger()
    else:
        _stop = _buy_stop_reason()                 # 추가전략은 종전에 매매 중지 확인이 없었다
        if _stop:
            logger.info(f"{tag} {symbol} {_stop} - 매수 건너뜀")
            return False, 0, None
        _flow = _flow_block_reason(XADD_KEY, 1 if sym_key == "kospi200" else -1)
        if _flow:
            logger.info(f"{tag} {symbol} {_flow}")
            return False, 0, None
        qty = _clamp_buy_qty(kis, symbol, int(qty), name, ledger, XADD_KEY)
    if qty <= 0:
        return (side == "sell"), 0, None
    res: dict = {}
    exc = False
    try:
        if side == "sell":
            ok = sell_all(kis, symbol, f"장중-{name}-{label}-{why}", max_qty=qty, tag=tag, result=res, fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
        else:
            ok = buy_fixed_qty(kis, symbol, qty, f"장중-{name}-{label}-{why}", tag=tag, result=res, fill_timeout_sec=INTRADAY_FILL_TIMEOUT_SEC)
    except Exception as e:
        logger.error(f"{tag} {symbol} {side} 실패: {e}")
        notify_alert("error", f"{name}({label}) {symbol} {side} 실패: {e}")
        ok, exc = bool(res.get("filled") and int(res.get("qty") or 0) > 0), True
    if ok and res.get("filled"):
        _ledger_record_fill(ledger, XADD_KEY, sym_key, side, res)
        done = int(res.get("qty") or 0)
        gone = qty - done - int(res.get("locked") or 0)
        if side == "sell" and gone > 0:
            _ledger_drop(ledger, XADD_KEY, sym_key, gone)
        _save_strategy_ledger(ledger)
        px = res.get("price")
        return True, done, (float(px) if px else None)
    if res.get("odno"):
        _register_pending(ledger, XADD_KEY, sym_key, side, res)
    elif res.get("ambiguous"):
        if side == "sell":
            _mark_unsure_sell(XADD_KEY, sym_key, qty)
        logger.error(f"{tag} {symbol} {side} 접수 여부 불명 - 계좌 잔고 확인 필요")
    elif not exc:
        logger.error(f"{tag} {symbol} {side} 주문 실패/거부")
        notify_alert("error", f"{name}({label}) {symbol} {side} 주문 실패")
    return False, 0, None


def _xadd_px(pt):
    try:
        k, i = float(pt.get("k200") or 0), float(pt.get("inv") or 0)
        return (k, i) if k > 0 and i > 0 else None
    except Exception:
        return None


def _xadd_close_inst(kis, iid: str, inst: dict) -> bool:
    ok_all = True
    for sk in ("kospi200", "inverse"):
        q = int(inst["qty"].get(sk, 0))
        if q > 0:
            try:                        # 늦게 체결된 매도가 정산되면 원장은 0 - 인스턴스 수량도 맞춘다
                if _load_strategy_ledger(strict=True)["strategies"][XADD_KEY][sk]["qty"] <= 0:
                    inst["qty"][sk] = 0
                    continue
            except Exception:
                pass
            ok, done, _p = _xadd_order(kis, "sell", sk, q, "종가청산", iid)
            inst["qty"][sk] = max(0, q - done) if ok else q
            ok_all = ok_all and ok and inst["qty"][sk] <= 0
    return ok_all


def _xadd_run_inst(kis, iid: str, inst: dict, opt: dict, now_sec: int, today_str: str, points: list) -> None:
    """인스턴스 1개 처리. iid: "_"(standalone, 크기 = xadd 전략 고정수량) 또는 전략키(크기 = 그 전략 고정수량)."""
    global _xadd_retry_after
    name = STRATEGY_NAME[XADD_KEY]
    tag = f"[추가전략 {iid}]"
    virt = (inst.get("mode") != "live")
    size_key = XADD_KEY if iid == "_" else iid
    if inst["phase"] == "closed":
        return
    p = inst.get("p") or _xadd_params(opt, today_str)
    # ---- 종가 청산 ----
    if now_sec >= p["close"]:
        if inst["phase"] == "idle" or (inst["qty"].get("kospi200", 0) <= 0 and inst["qty"].get("inverse", 0) <= 0):
            inst["phase"] = "closed"
            _xadd_save_state()
            return
        ok = _xadd_close_inst(kis, iid, inst)
        _xadd_save_state()
        if not ok:
            _xadd_retry_after = time.time() + 10
            logger.warning(f"{tag} 종가 청산 체결 미확인 - 10초 뒤 재시도(15:25 일괄 청산이 마지막 방어선)")
        else:
            inst["phase"] = "closed"
            _xadd_save_state()
        return
    if now_sec < p["start"] or _market_halted():
        return
    # ---- 진입: 시작 시각 이후 첫 표본 ----
    if inst["phase"] == "idle":
        first = next((pt for pt in points if pt.get("t") and _secs(pt["t"]) >= p["start"] and _xadd_px(pt)), None)
        if first is None:
            return
        ts = _secs(first["t"])
        if now_sec - ts > V_SLOT_LAG_SEC + 60:
            logger.warning(f"{tag} 시작 이후 첫 표본({first['t']})이 너무 오래돼 오늘 진입 안 함(재시작/공백)")
            inst["phase"] = "closed"
            _xadd_save_state()
            return
        pk, pi = _xadd_px(first)
        _last_prices["kospi200"], _last_prices["inverse"] = pk, pi
        with _virtual_ctx(virt):
            base_q = int(get_trade_qty(KOSPI200_SYMBOL, key=size_key))
            qk = base_q if virt else _scaled_qty(base_q, float(opt.get("scale", 0.5)))
            qi = _amount_to_qty(qk * pk, pi) if qk > 0 else 0
            if qk <= 0 or qi <= 0:
                logger.warning(f"{tag} 진입 수량 0(KODEX200 {qk}주·인버스 {qi}주) - 오늘 진입 안 함")
                inst["phase"] = "closed"
                _xadd_save_state()
                return
            ok1, d1, p1 = _xadd_order(kis, "buy", "kospi200", qk, "진입-KODEX200", iid)
            if not ok1 or d1 <= 0:
                logger.warning(f"{tag} KODEX200 진입 미확정/실패 - 오늘 진입 안 함")
                inst["phase"] = "closed"
                _xadd_save_state()
                return
            ok2, d2, p2 = _xadd_order(kis, "buy", "inverse", qi, "진입-인버스", iid)
            if not ok2 or d2 <= 0:
                logger.error(f"{tag} 인버스 진입 실패 - KODEX200 단독 노출을 막기 위해 되돌림")
                notify_alert("warning", f"{name}({iid}) 인버스 진입 실패 - KODEX200 {d1}주 되돌림")
                _xadd_order(kis, "sell", "kospi200", d1, "진입실패-되돌림", iid)
                inst["phase"] = "closed"
                _xadd_save_state()
                return
        inst.update(phase="open", p=p, base={"k": p1 or pk, "i": p2 or pi}, last_ts=ts, pending=None,
                    qty={"kospi200": d1, "inverse": d2}, n_trig=0)
        _xadd_save_state()
        logger.info(f"{tag} 진입 KODEX200 {d1}주@{p1 or pk:,.0f} / 인버스 {d2}주@{p2 or pi:,.0f} ({'가상' if virt else '실매매'}, 발동 {p['trigger']:g}% · 이동 {p['shift'] * 100:g}%)")
        return

    # ---- 보유 중: 새 표본마다 발동 판정 → 다음 표본에서 이동 ----
    base = inst["base"]
    for pt in points:
        if not pt.get("t"):
            continue
        ts = _secs(pt["t"])
        px = _xadd_px(pt)
        if ts <= inst["last_ts"] or ts >= p["close"] or px is None:
            continue
        pk, pi = px
        _last_prices["kospi200"], _last_prices["inverse"] = pk, pi
        inst["last_ts"] = ts
        fresh = (now_sec - ts) <= V_SLOT_LAG_SEC
        pend = inst.get("pending")
        if pend:
            inst["pending"] = None
            if not fresh:
                logger.warning(f"{tag} 이동 체결 표본({pt['t']})이 늦어 건너뜀 - 기준가 유지")
                continue
            win, lose = pend["win"], pend["lose"]
            wp, lp = (pk, pi) if win == "kospi200" else (pi, pk)
            wq = int(inst["qty"].get(win, 0) * p["shift"] + 0.5)
            if wq <= 0:
                logger.info(f"{tag} 이동 수량 0주(보유 너무 적음) - 건너뜀")
                _xadd_save_state()
                continue
            with _virtual_ctx(virt):
                _stop = _buy_stop_reason()
                if _stop:                          # 매수가 막힌 상태에서 한쪽만 팔면 순노출이 생기므로 이동 전체를 건너뛴다
                    logger.info(f"{tag} {_stop} - 이번 이동 건너뜀(기준가 유지)")
                    _xadd_save_state()
                    continue
                okw, dw, pw = _xadd_order(kis, "sell", win, wq, "이동-수익쪽매도", iid)
                if not okw or dw <= 0:
                    logger.warning(f"{tag} 수익쪽 매도 미확정 - 이번 이동 건너뜀(기준가 유지)")
                    _xadd_save_state()
                    continue
                inst["qty"][win] = max(0, inst["qty"].get(win, 0) - dw)
                pw = pw or wp
                lq = int(dw * pw / lp + 0.5)
                okl, dl, pl = (False, 0, None)
                if lq > 0:
                    okl, dl, pl = _xadd_order(kis, "buy", lose, lq, "이동-손실쪽매수", iid)
                    if okl:
                        inst["qty"][lose] = inst["qty"].get(lose, 0) + dl
            bk = {win: pw, lose: (pl or lp)}
            base["k"], base["i"] = bk["kospi200"], bk["inverse"]
            inst["n_trig"] = int(inst.get("n_trig", 0)) + 1
            _xadd_save_state()
            logger.info(f"{tag} 이동 #{inst['n_trig']}: {'KODEX200' if win == 'kospi200' else '인버스'} {dw}주 매도@{pw:,.0f} → "
                        f"{'인버스' if win == 'kospi200' else 'KODEX200'} {dl}주 매수@{(pl or lp):,.0f}" + ("" if okl else " (매수 미체결/0주)"))
            return                                    # 이번 틱은 여기까지(다음 틱에 이어서)
        rk, ri = (pk / float(base["k"]) - 1) * 100, (pi / float(base["i"]) - 1) * 100
        hit = [(r, sk) for r, sk in ((rk, "kospi200"), (ri, "inverse")) if r >= p["trigger"]]
        if hit:
            win = max(hit, key=lambda x: x[0])[1]
            inst["pending"] = {"win": win, "lose": "inverse" if win == "kospi200" else "kospi200", "sig_ts": ts}
            logger.info(f"{tag} 발동 신호({pt['t']}): KODEX200 {rk:+.2f}% / 인버스 {ri:+.2f}% → 다음 표본에서 {'KODEX200' if win == 'kospi200' else '인버스'} {p['shift'] * 100:g}% 이동")
    _xadd_save_state()


def _xadd_tick_impl(kis) -> None:
    now = datetime.now(KST)
    if not is_trading_day(now.date()):
        return
    opt = _verify_options().get("xadd") or {}
    cfg_mode = opt.get("mode", "off")
    today_str = now.date().isoformat()
    state = _xadd_load_state(today_str)
    if cfg_mode == "off" and not state["inst"]:
        return
    if time.time() < _xadd_retry_after:
        return
    day_mode = state.get("mode") or cfg_mode      # 그날 처음 정한 모드를 끝까지 유지(가상/실매매 원장 혼선 방지)
    with _virtual_ctx(day_mode != "live"):
        _xadd_tick_body(kis, opt, cfg_mode, day_mode, state, now, today_str)


def _xadd_tick_body(kis, opt: dict, cfg_mode: str, day_mode: str, state: dict, now, today_str: str) -> None:
    now_sec = _secs(now.strftime("%H:%M:%S"))
    ledger = _load_strategy_ledger()
    # 새 인스턴스: 켜져 있고 모드가 그날 모드와 같을 때만(standalone + 고른 전략). 이미 있는 인스턴스는 계속 관리한다.
    if cfg_mode != "off" and cfg_mode == day_mode:
        want = (["_"] if opt.get("standalone", True) else []) + [k for k in (opt.get("keys") or []) if k != XADD_KEY]
        for iid in want:
            if iid not in state["inst"]:
                if day_mode != "live" and _has_real_activity(ledger, XADD_KEY):      # 실매매 이력이 있는 날은 가상 인스턴스를 만들지 않음
                    break
                state["mode"] = day_mode
                state["inst"][iid] = {"phase": "idle", "mode": day_mode, "qty": {"kospi200": 0, "inverse": 0}}
                _xadd_save_state()
    if not state["inst"]:
        return
    points = _load_similarity_history(today_str).get("points") or []
    for iid in list(state["inst"].keys()):
        _xadd_run_inst(kis, iid, state["inst"][iid], opt, now_sec, today_str, points)
    # ---- 정리: 모든 인스턴스가 끝났는데 원장에 남은 수량이 있으면(미확정 주문 정산 등) 전량 청산 ----
    if all(v["phase"] == "closed" for v in state["inst"].values()):
        closes = [(v.get("p") or _xadd_params(opt, today_str))["close"] for v in state["inst"].values()]
        if now_sec >= min(closes):
            ledger = _load_strategy_ledger()
            if ledger.get("pending"):
                _settle_pending_orders(kis)
                return
            for sk in ("kospi200", "inverse"):
                q = ledger["strategies"][XADD_KEY][sk]["qty"]
                if q > 0:
                    _xadd_order(kis, "sell", sk, q, "잔여청산", "정리")


def _xadd_tick_guarded(kis) -> None:
    global _xadd_err_ts
    if time.time() - _xadd_err_ts < 30:
        return
    try:
        _xadd_tick_impl(kis)
    except Exception as e:
        _xadd_err_ts = time.time()
        logger.error(f"[추가전략] 처리 실패(다른 전략에는 영향 없음): {e}")
        notify_alert("error", f"추가전략 처리 실패: {e}")


_xadd_tick_guarded.live_flag = "xadd_enabled"


def _run_virtual_strategies(kis, signals: dict, similarity_pct: dict, cfg: dict, allowed_keys,
                            index_value, state: dict, today_str: str) -> None:
    """매매 미적용 전략을 가상 원장으로 돌린다(실주문/실원장 무관). 실패해도 실매매에 영향 없음."""
    try:
        real = _load_strategy_ledger()
        modes = set(cfg.get("modes") or [])
        _vnow = datetime.now(KST)
        _vs = lambda m: _mode_started(cfg, m, _vnow)      # ⭐ 전략별 시작시각 전에는 가상매매도 하지 않는다
        with _virtual_ctx(True):
            if STRATEGY_MODE_CONSENSUS not in modes and _vs(STRATEGY_MODE_CONSENSUS) and not _has_real_activity(real, CONSENSUS_KEY):
                _handle_consensus_trade(kis, signals, cfg, True, True, 0, today_str, allowed_keys)
            if STRATEGY_MODE_PAIR not in modes and _vs(STRATEGY_MODE_PAIR) and not _has_real_activity(real, PAIR_KEY):
                _handle_pair_trade(kis, signals, cfg, True, True, 0, today_str, allowed_keys)
            if STRATEGY_MODE_SIMILARITY not in modes and _vs(STRATEGY_MODE_SIMILARITY) and not _has_real_activity(real, SIMILARITY_KEY):
                _handle_similarity_trade(kis, signals, similarity_pct, cfg, True, True, 0, today_str)
            for key in STRATEGY_KEYS:
                if (STRATEGY_MODE_INDIVIDUAL in modes and key in cfg["enabled"]) or _has_real_activity(real, key) \
                        or not _vs(STRATEGY_MODE_INDIVIDUAL):
                    continue
                sig = signals.get(key)
                if sig is None:
                    continue
                prev, cur, direction = sig
                if prev is None or direction not in ("up", "down") or key not in allowed_keys:
                    continue
                try:
                    _run_strategy_trade(kis, key, direction, prev, cur, cfg["directions"][key])
                except Exception as e:
                    logger.warning(f"[가상매매][{STRATEGY_NAME[key]}] 실패(무시): {e}")
            if not cfg.get("idx_momentum_enabled") and _vs(STRATEGY_MODE_IDX_MOMENTUM) and not _has_real_activity(real, IDX_MOMENTUM_KEY):
                vcfg = dict(cfg)
                vcfg["idx_momentum_enabled"] = True
                _handle_idx_momentum_trade(kis, index_value, vcfg, state, True, True, 0, today_str)
            if not cfg.get("s5u_enabled") and _vs(STRATEGY_MODE_S5U) and not _has_real_activity(real, S5U_KEY):
                vcfg = dict(cfg)
                vcfg["s5u_enabled"] = True
                _handle_s5u_trade(kis, index_value, vcfg, state, True, True, 0, today_str)
    except Exception as e:
        logger.warning(f"[가상매매] 처리 실패(실매매에는 영향 없음): {e}")


CLOSE_PRICE_HMS = "15:30:30"       # 이 시각부터의 현재가 = 종가. 가상/모의 청산은 이때까지 기다린다
CLOSE_FALLBACK_HMS = "15:39:00"    # 이때까지 종가 조회에 실패하면 마지막 가격 사용


def _virtual_liquidate(kis) -> None:
    """15:30 이후 가상 원장 보유분을 종가로 전량 가상 청산해 실현손익을 확정한다."""
    now_hms = datetime.now(KST).strftime("%H:%M:%S")
    if now_hms < CLOSE_PRICE_HMS:
        return
    with _virtual_ctx(True):
        ledger = _load_strategy_ledger()
        changed = False
        for sym_key, symbol in (("kospi200", KOSPI200_SYMBOL), ("inverse", INVERSE_SYMBOL)):
            need = [k for k in ALL_LEDGER_KEYS if ledger["strategies"][k][sym_key]["qty"] > 0]
            if not need:
                continue
            if now_hms >= CLOSE_FALLBACK_HMS:
                px = _virtual_price(kis, symbol)
            else:                      # 마지막 가격(15:30 전 값)으로 대신하지 않고 다음 루프에서 재시도
                try:
                    px = float((_get_price_quick(kis, symbol).get("output", {}) or {}).get("stck_prpr", 0)) or None
                except Exception:
                    px = None
            if not px:
                logger.warning(f"[가상청산] {symbol} 가격 조회 실패 - 이번 회차 가상 청산 건너뜀(다음 루프 재시도)")
                continue
            for k in need:
                _ledger_sell(ledger, k, sym_key, ledger["strategies"][k][sym_key]["qty"], px)
                changed = True
        if changed:
            _save_strategy_ledger(ledger)
            logger.info("[가상매매] 가상 포지션 종가 전량 청산 완료")


_intraday_fail_ts = 0.0  # 마지막 조회 실패 시각(재시도 백오프용, 메모리)


def _mode_interval_secs(cfg: dict, modes) -> dict:
    """⭐ 2026-10-16: 선택된 방식 중 자기 간격(분)을 지정한 방식의 {mode: 초}. 지정 없음(0)이면 포함하지 않는다."""
    out = {}
    for m, key in MODE_INTERVAL_KEYS.items():
        if m not in modes:
            continue
        mins = cfg.get(key) or 0
        if isinstance(mins, (int, float)) and not isinstance(mins, bool) and mins > 0:
            out[m] = int(mins) * 60
    return out


def _price_mode_interval_secs(cfg: dict, modes) -> dict:
    """⭐ 2026-10-18: 지수반등/S5U 중 자기 간격(분)을 지정한 전략의 {mode: 초}. 0/미지정이면 포함하지 않는다(공통 간격)."""
    out = {}
    for m, key in PRICE_MODE_INTERVAL_KEYS.items():
        if m not in modes:
            continue
        mins = cfg.get(key) or 0
        if isinstance(mins, (int, float)) and not isinstance(mins, bool) and mins > 0:
            out[m] = int(mins) * 60
    return out


def _price_mode_due(state: dict, mode: str, price_iv: dict, global_due: bool, now_ts: float, tick_sec: int) -> bool:
    """⭐ 2026-10-18: 지수반등/S5U의 이번 틱 실행 여부. 자기 간격이 없으면 공통 간격(global_due), 있으면 자기 타이머."""
    if mode not in price_iv:
        return global_due
    last = state.setdefault("price_last_ts", {})
    if now_ts - float(last.get(mode) or 0.0) >= price_iv[mode] - _due_slack_sec(tick_sec):
        last[mode] = now_ts
        return True
    return False


def _tick_interval_sec(global_sec: int, mode_iv: dict) -> int:
    """공통 간격과 방식별 간격의 최대공약수 = 데이터 조회(틱) 주기. 그래야 모든 방식이 자기 간격의 정수배 틱에서 판정된다."""
    g = max(int(global_sec), 1)
    for v in mode_iv.values():
        g = math.gcd(g, max(int(v), 1))
    return max(g, 10)


def _due_slack_sec(tick_sec: int) -> float:
    return min(10.0, tick_sec * 0.4)    # 메인 루프 지연(2초 간격 등)으로 한 틱 일찍/늦게 도는 것을 흡수


def _eval_mode_signals(state: dict, mode: str, values: dict, iv_sec: int, now_ts: float, tick_sec: int):
    """⭐ 2026-10-16: 자기 간격을 지정한 방식 전용 신호. 방식마다 자기 기준값(bases)·마지막 측정값(last)·마지막 판정 시각을 가진다
    (공통 신호의 signal_base와 독립). 아직 간격이 안 됐으면 None. 반환 형식은 공통 signals와 같다: {key: (prev, cur, direction)}."""
    me = state.setdefault("mode_eval", {}).setdefault(mode, {"last_ts": 0.0, "last": {}, "bases": {}})
    if now_ts - float(me.get("last_ts") or 0.0) < iv_sec - _due_slack_sec(tick_sec):
        return None
    sigs = {}
    for key in STRATEGY_KEYS:
        cur = values.get(key)
        if cur is None or cur == 0:        # 미발표(0)/필드 없음은 기준값으로 쓰지 않는다(공통 신호와 동일 규칙)
            sigs[key] = None
            continue
        prev = me["last"].get(key)
        base = me["bases"].get(key)
        if base is None:
            base = prev
        min_chg = STRATEGY_MIN_CHANGE_AMT.get(key, 0)
        if base is None:
            direction = None
            me["bases"][key] = cur
        elif cur == base or abs(cur - base) < min_chg:
            direction = "flat"
        else:
            direction = "up" if cur > base else "down"
            me["bases"][key] = cur
        me["last"][key] = cur
        sigs[key] = (base if direction in ("up", "down") else prev, cur, direction)
    me["last_ts"] = now_ts
    return sigs


def _seed_index_extremes(kis, state: dict, index_value) -> None:
    """⭐ v5.27(E3): 직전 get_index_price 응답에 들어 있는 거래소 시가/저가(get_index_detail, 추가 API 호출 없음)로
    S5U 시가(s5u.open)와 S5U/지수반등의 당일 저점(day_low)을 채운다. 전략 시작시각 전의 움직임도 반영하기 위함.
    - 시가: 아직 없을 때만 채운다. - 저점: min()으로만 낮춘다(지수반등은 항상, S5U는 청산 후 재무장 전까지만).
    값이 지수 현재가 대비 비정상(±20% 초과)이면 무시한다. 실패해도 매매 로직에는 영향 없다."""
    if not INDEX_EXTREMES_FROM_EXCHANGE or index_value is None or get_index_detail is None:
        return
    try:
        det = get_index_detail(kis, INTRADAY_INDEX_CODE) or {}
        op, lo = det.get("open"), det.get("low")
        ok = lambda v: isinstance(v, (int, float)) and v > 0 and 0.8 <= (v / index_value) <= 1.25
        su = state.setdefault("s5u", {"open": None, "day_low": None, "entry_high": None, "entry_idx": None, "rearmed": False})
        im = state.setdefault("idx_momentum", {"day_low": None, "entry_high": None})
        if ok(op) and su.get("open") is None:
            su["open"] = float(op)
        if ok(lo):
            lo = min(float(lo), float(index_value))
            if im.get("day_low") is None or lo < im["day_low"]:
                im["day_low"] = lo
            if not su.get("rearmed") and (su.get("day_low") is None or lo < su["day_low"]):
                su["day_low"] = lo
    except Exception as e:
        logger.debug(f"[지수시가/저가] 거래소 값 반영 실패(무시): {e}")


def _index_only_fallback(kis, state: dict, cfg: dict, price_iv: dict, interval_sec: int,
                         now_ts: float, tick_sec: int, today_str: str) -> None:
    """⭐ v5.29: 투자주체 매매동향 조회가 실패한 틱에서도 지수 기반 전략(지수반등/S5U)은 계속 판단·매매한다.
    두 전략은 투자주체 값을 쓰지 않고 지수만 쓰는데, 종전엔 투자주체 조회가 실패하면 함수가 통째로 반환돼
    (손절/청산 포함) 지수 전략 판단이 멈췄다. 이 함수는 정상 경로와 같은 순서·같은 안전장치를 쓴다.
    - 공통 타이머(global_last_ts)는 건드리지 않는다(투자주체 신호의 간격 판정에 영향 없음).
    - 실패해도 예외를 밖으로 내지 않는다(호출부는 곧바로 반환)."""
    if not (cfg.get("idx_momentum_enabled") or cfg.get("s5u_enabled")):
        return
    try:
        try:
            index_value = get_index_price(kis, INTRADAY_INDEX_CODE)
        except Exception as e:
            logger.warning(f"[지수전략] 투자주체 조회 실패 중 지수 조회도 실패 - 이번 틱 지수 전략 건너뜀: {e}")
            return
        _seed_index_extremes(kis, state, index_value)
        g_due = (now_ts - float(state.get("global_last_ts") or 0.0)) >= interval_sec - _due_slack_sec(tick_sec)
        idx_due = bool(cfg.get("idx_momentum_enabled")) and _price_mode_due(state, STRATEGY_MODE_IDX_MOMENTUM, price_iv, g_due, now_ts, tick_sec)
        s5u_due = bool(cfg.get("s5u_enabled")) and _price_mode_due(state, STRATEGY_MODE_S5U, price_iv, g_due, now_ts, tick_sec)
        if not (idx_due or s5u_due):
            _save_intraday_state(state)
            return
        trading_on = get_trading_enabled()
        _ensure_last_prices(kis)
        actionable = bool(
            (idx_due and _idx_momentum_actionable(index_value, cfg, state))
            or (s5u_due and _s5u_actionable(index_value, cfg, state)))
        pending_n = _settle_pending_orders(kis)
        _set_warning("pending", f"미확정 주문 {pending_n}건 - 확정 전까지 신규 매매 보류" if pending_n else None)
        recon_ok = True
        if actionable and pending_n == 0:
            recon_ok = _ledger_reconcile(kis)
        can_trade = pending_n == 0 and recon_ok
        logger.info("[지수전략] 투자주체 조회 실패 중이지만 지수 전략(지수반등/S5U)은 계속 판단합니다")
        if idx_due:
            _handle_idx_momentum_trade(kis, index_value, cfg, state, trading_on, can_trade, pending_n, today_str)
        if s5u_due:
            _handle_s5u_trade(kis, index_value, cfg, state, trading_on, can_trade, pending_n, today_str)
        _save_intraday_state(state)
        _push_strategy_summary()
    except Exception as e:
        logger.error(f"[지수전략] 조회 실패 중 지수 전략 처리 예외(무시): {e}")
        try:
            _save_intraday_state(state)
        except Exception:
            pass


def intraday_trend_check_and_trade(kis) -> None:
    """
    09:30~15:20 사이, 대시보드에서 설정한 매매간격(get_check_interval(), 초)이 지날 때마다
    코스피 지수 전체(개별종목 아님, INTRADAY_TREND_MARKET_CODE)의 개인/외국인/기관 순매수
    누적금액(순매수 대금)을 한 번에 조회하고, 각 주체별로 직전 체크 대비 증가/감소를 판정한다.

    ⭐ 2026-09-21: 세 투자주체 모두 항상 측정/기록/표시하지만, 실제 매매는 대시보드에서 "매매 적용"으로
    선택된 주체만 한다. 여러 주체를 선택하면 각자 독립 전략(자기 포지션 원장, 자기 방향 설정)으로
    따로 매매한다(_run_strategy_trade). 종목별 매매 방식은 종전 개인 전략과 같다:
      - KODEX200 매수: 자기 몫(인버스+KODEX200) 전량매도 → KODEX200 get_trade_qty주 매수
      - 인버스 매수:   자기 KODEX200 몫 전량매도 → 인버스 get_trade_qty주 추가매수
    어느 방향에 무엇을 살지는 주체별 "매매 방향"(follow: 증가→KODEX200/감소→인버스, reverse: 반대).
    당일 첫 체크(직전값 없음)는 기준값만 기록하고 매매하지 않는다. 조회 실패 시 last_check_ts를
    갱신하지 않고 INTRADAY_CHECK_RETRY_SEC 뒤 재시도한다. 외국인/기관 필드가 응답에 없으면 그
    주체만 이번 체크에서 건너뛴다(개인 필드는 필수).

    체크 간격은 매 호출마다 get_check_interval()을 읽으므로(30초 TTL 캐시) 대시보드에서 바꾸면
    재시작 없이 다음 주기에 반영되고, last_check_ts를 상태파일에 저장해 재시작해도 유지된다.
    get_trading_enabled()가 False(대시보드 "중지")면 신호 감지/기준값 갱신은 계속하되 매매만 안 한다.
    ⚠️ 당일 종가전 강제청산(intraday_final_liquidation)은 이 스위치와 무관하게 항상 실행된다.
    ⚠️ get_investor_trend_market()의 응답 필드명은 아직 실거래로 검증되지 않았다(kis_client_v2.py 참조).
    """
    global _intraday_fail_ts, _fail_streak
    state = _load_intraday_state()
    today_str = datetime.now(KST).date().isoformat()

    if state.get("date") != today_str:
        state = _new_intraday_state(today_str, state.get("final_sell_done_date"))
        _warnings.clear()

    interval_sec = get_check_interval()
    cfg = get_strategy_settings()
    modes = set(cfg.get("modes") or [])      # ⭐ 2026-10-11: 복수 선택 - 선택된 방식은 각자 전용 원장으로 병행 매매
    mode_iv = _mode_interval_secs(cfg, modes)           # ⭐ 2026-10-16: 방식별 간격(분→초)
    price_iv = _price_mode_interval_secs(cfg, modes)    # ⭐ 2026-10-18: 지수반등/S5U 자기 간격(분→초)
    tick_sec = _tick_interval_sec(interval_sec, {**mode_iv, **price_iv})
    # ⭐ 2026-10-18: 전략별 시작시각 - 아직 시작 전인 전략은 이번 체크에서 판단/매매하지 않는다(측정/기록은 계속).
    #   cfg_all 은 가상매매 판정용 원본(선택된 방식이 아직 시작 전이라는 이유로 가상매매로 새지 않게 한다).
    cfg_all = cfg
    _now_k = datetime.now(KST)
    modes = {m for m in modes if _mode_started(cfg_all, m, _now_k)}
    cfg = dict(cfg_all)
    cfg["idx_momentum_enabled"] = bool(cfg_all.get("idx_momentum_enabled")) and _mode_started(cfg_all, STRATEGY_MODE_IDX_MOMENTUM, _now_k)
    cfg["s5u_enabled"] = bool(cfg_all.get("s5u_enabled")) and _mode_started(cfg_all, STRATEGY_MODE_S5U, _now_k)
    now_ts = time.time()
    if now_ts - state.get("last_check_ts", 0.0) < tick_sec:
        return  # 아직 (조회 주기=공통/방식별 간격의 최대공약수)가 지나지 않음
    if now_ts - _intraday_fail_ts < INTRADAY_CHECK_RETRY_SEC:
        return  # 직전 조회 실패 후 재시도 대기 중
    if _market_halted():
        return  # ⭐ 2026-10-17: 거래정지 의심 중에는 투자주체 신호 평가·주문 보류(재개 후 다음 체크부터)

    try:
        trend = get_investor_trend_market(kis, INTRADAY_TREND_MARKET_CODE)
        values = {k: _trend_val(trend, k) for k in STRATEGY_KEYS}
        if values["personal"] is None:
            raise ValueError("개인 순매수 값이 응답에 없음")
    except Exception as e:
        _intraday_fail_ts = time.time()
        _fail_streak += 1
        logger.error(f"[투자주체매매동향] 코스피({INTRADAY_TREND_MARKET_CODE}) 조회 실패({_fail_streak}회 연속) - {INTRADAY_CHECK_RETRY_SEC}초 후 재시도: {e}")
        if _fail_streak == CHECK_FAIL_ALERT_COUNT:
            notify_alert("error", f"투자주체 매매동향 조회 {_fail_streak}회 연속 실패: {str(e)[:120]}")
        if _fail_streak >= CHECK_FAIL_ALERT_COUNT:
            _set_warning("fail", f"투자주체 매매동향 조회 {_fail_streak}회 연속 실패 - 신호 갱신 안 됨")
            _push_strategy_summary()
        _index_only_fallback(kis, state, cfg, price_iv, interval_sec, now_ts, tick_sec, today_str)   # ⭐ v5.29
        return
    _fail_streak = 0
    _set_warning("fail", None)

    logger.info(f"[투자주체매매동향][간격 {interval_sec}초] 코스피 순매수 누적금액 - "
                + ", ".join(f"{STRATEGY_NAME[k]} {_fmt_amt(values[k])}원" for k in STRATEGY_KEYS))

    # ⭐ 2026-09-21: 그래프용 코스피 지수. 지수 조회가 실패해도 체크/매매는 그대로 진행한다
    # (지수는 표시 전용) - 실패 시 그 점의 지수만 비운다.
    try:
        index_value = get_index_price(kis, INTRADAY_INDEX_CODE)
    except Exception as e:
        index_value = None
        logger.warning(f"[투자주체매매동향] 지수 조회 실패(그래프의 지수만 비움, 매매에는 영향 없음): {e}")
    _seed_index_extremes(kis, state, index_value)     # ⭐ v5.27(E3)

    now = datetime.now(KST)
    slot = now.strftime("%H:%M:%S")
    signals = {}
    # ⭐ 2026-10-16: 공통 매매간격이 지났을 때만 공통 신호(표시용/방식별 간격 미지정 방식용)를 판정한다.
    global_due = (now_ts - float(state.get("global_last_ts") or 0.0)) >= interval_sec - _due_slack_sec(tick_sec)
    idx_due = _price_mode_due(state, STRATEGY_MODE_IDX_MOMENTUM, price_iv, global_due, now_ts, tick_sec)   # ⭐ 2026-10-18
    s5u_due = _price_mode_due(state, STRATEGY_MODE_S5U, price_iv, global_due, now_ts, tick_sec)
    for key in (STRATEGY_KEYS if global_due else ()):
        cur = values[key]
        if cur is None:
            logger.warning(f"[{STRATEGY_NAME[key]}] 순매수 필드가 응답에 없음 - 이번 체크는 이 주체를 건너뜀 "
                           f"(kis_client_v2.py _MARKET_TREND_AMOUNT_FIELD_CANDIDATES와 최초 응답 로그 확인)")
            signals[key] = None
            continue
        if cur == 0:
            # 잠정치 미발표 등으로 0이 오면 기준값/신호로 쓰지 않는다(다음 체크에서 가짜 "증가"가 나오는 것 방지).
            logger.warning(f"[{STRATEGY_NAME[key]}] 순매수 값 0 - 미발표로 보고 이번 체크는 건너뜀(기준값 유지)")
            signals[key] = None
            continue
        st = state["strategies"][key]
        prev = st["last_value"]                 # 직전 체크 측정값(표시용)
        base = st.get("signal_base")            # 신호 판정 기준값
        if base is None:
            base = prev
        min_chg = STRATEGY_MIN_CHANGE_AMT.get(key, 0)
        # 표시(direction)와 매매 판단이 어긋나지 않도록 비교 결과를 한 번만 계산해 상태에 저장한다.
        if base is None:
            direction = None
            st["signal_base"] = cur
        elif cur == base or abs(cur - base) < min_chg:
            direction = "flat"       # 변화 없음/최소 변화량 미만: 신호 아님, 기준값은 유지해 누적 변화를 본다
        else:
            direction = "up" if cur > base else "down"
            st["signal_base"] = cur
        st["prev_value"] = prev
        st["last_value"] = cur                  # 표시용 현재값은 항상 최신 측정값
        st["direction"] = direction
        st["last_checked_slot"] = slot
        signals[key] = (base if direction in ("up", "down") else prev, cur, direction)

    state["last_check_ts"] = time.time()
    if global_due:
        state["global_last_ts"] = now_ts
    _save_intraday_state(state)
    _append_intraday_history(now, values, index_value)
    _push_intraday_history()

    trading_on = get_trading_enabled()
    _ensure_last_prices(kis)
    # ⭐ 2026-10-16: 방식별 신호. 간격을 따로 지정한 방식은 자기 기준값/주기로 판정, 아니면 공통 신호(공통 간격이 된 틱에서만).
    sig_mode = {}
    for _m in MODE_INTERVAL_KEYS:
        if _m not in modes:
            continue
        if _m in mode_iv:
            sig_mode[_m] = _eval_mode_signals(state, _m, values, mode_iv[_m], now_ts, tick_sec)
        else:
            sig_mode[_m] = signals if global_due else None
    if mode_iv:
        _save_intraday_state(state)
    # ⭐ 2026-09-23 신규: "유사도 최고(자동)" 모드는 매 체크마다 이 값을 다시 계산해서
    # 그 시점에 가장 높은 주체를 고른다(1분 고정 간격 표본 기반이라 체크 간격보다 갱신이
    # 느릴 수 있음 - _latest_similarity_pct 참조). 다른 모드에서도 대시보드 표시용으로 쓰이므로
    # 매 체크 항상 계산해 둔다(로컬 파일만 읽어 계산하므로 API 호출 부담은 없음).
    similarity_pct = _latest_similarity_pct()
    # ⭐ 2026-09-26 신규: 리더선정 임계값을 모든 매매 방식(개별/다수결/2개조합/유사도최고) 공통
    # 게이트로 적용한다 - 임계값 미만인 주체는 신호가 있어도 그 방식의 판단/매매에서 제외한다.
    similarity_threshold = cfg.get("similarity_leader_threshold", SIMILARITY_LEADER_THRESHOLD_DEFAULT)
    allowed_keys = {k for k in STRATEGY_KEYS if _similarity_gate_ok(k, similarity_pct, similarity_threshold)}

    # ⭐ 2026-09-23: 매매 방식이 네 가지다 - 대시보드 "매매 방식"에서 하나만 선택한다.
    #   individual(개별) - 종전 동작대로 선택된 주체가 각자 독립적으로 매매.
    #   consensus(다수결) - 개인/외국인/기관 3개 신호 중 2개 이상 같은 방향일 때만,
    #     그 방향으로 합의(CONSENSUS_KEY) 전략 하나가 매매한다.
    #   pair(2개 조합) - 대시보드에서 수동으로 고른 2개 주체가 서로 같은 방향일 때만,
    #     그 방향으로 조합(PAIR_KEY) 전략 하나가 매매한다.
    #   similarity(유사도 최고/자동) - 유사도가 가장 높은 주체 하나를 자동으로 골라(체크마다
    #     전환될 수 있음) 그 주체의 신호로 전용(SIMILARITY_KEY) 전략 하나가 매매한다.
    # ⭐ 2026-10-11 변경: 위 방식들을 하나만 고르던 것을 복수 선택으로 바꿨다. 선택된 방식마다 독립적으로
    # 판정/매매하고(각자 전용 원장), 하나라도 매매할 게 있으면 actionable이 된다.
    # (지수반등/B8b/A10b는 주체 신호를 쓰지 않으며 각자의 판정/틱에서 따로 처리한다.)
    actionable = False
    if sig_mode.get(STRATEGY_MODE_CONSENSUS) is not None:
        consensus_dir = _compute_consensus_signal(sig_mode[STRATEGY_MODE_CONSENSUS], allowed_keys)
        actionable = actionable or (trading_on and consensus_dir in ("up", "down"))
    if sig_mode.get(STRATEGY_MODE_PAIR) is not None:
        pair_dir = _compute_pair_signal(sig_mode[STRATEGY_MODE_PAIR], cfg.get("pair_keys") or list(PAIR_KEYS_DEFAULT), allowed_keys)
        actionable = actionable or (trading_on and pair_dir in ("up", "down"))
    if sig_mode.get(STRATEGY_MODE_SIMILARITY) is not None:
        _sim_top_key = _select_similarity_top_key(similarity_pct, cfg.get("similarity_top_threshold", similarity_threshold))
        _sim_top_sig = sig_mode[STRATEGY_MODE_SIMILARITY].get(_sim_top_key) if _sim_top_key else None
        actionable = actionable or (trading_on and bool(_sim_top_sig) and _sim_top_sig[2] in ("up", "down"))
    if sig_mode.get(STRATEGY_MODE_INDIVIDUAL) is not None:
        _si = sig_mode[STRATEGY_MODE_INDIVIDUAL]
        actionable = actionable or (trading_on and any(k in cfg["enabled"] and k in allowed_keys and _si.get(k)
                                                       and _si[k][2] in ("up", "down") for k in STRATEGY_KEYS))
    # ⭐ 2026-09-26 신규: "전략5(지수반등)"는 위 매매 방식(1~4)과 완전히 독립적으로 병행
    # 실행되므로, 이번 체크에서 진입/청산 조건을 만족할지 미리 판정해 actionable에 합쳐야
    # (그래야 필요할 때 아래 원장대조가 함께 돈다) 한다.
    if idx_due and _idx_momentum_actionable(index_value, cfg, state):
        actionable = True
    if s5u_due and _s5u_actionable(index_value, cfg, state):    # ⭐ 2026-10-18: S5U
        actionable = True

    pending_n = _settle_pending_orders(kis)     # 신호 유무와 무관하게 미확정 주문은 계속 정산
    _set_warning("pending", f"미확정 주문 {pending_n}건 - 확정 전까지 신규 매매 보류" if pending_n else None)
    recon_ok = True
    if actionable and pending_n == 0:
        recon_ok = _ledger_reconcile(kis)
    can_trade = pending_n == 0 and recon_ok

    # 선택된 방식을 각각 실행한다(한 방식의 실패/보류가 다른 방식을 막지 않는다 - 핸들러가 자체 예외 처리).
    if sig_mode.get(STRATEGY_MODE_CONSENSUS) is not None:
        _handle_consensus_trade(kis, sig_mode[STRATEGY_MODE_CONSENSUS], cfg, trading_on, can_trade, pending_n, today_str, allowed_keys)
    if sig_mode.get(STRATEGY_MODE_PAIR) is not None:
        _handle_pair_trade(kis, sig_mode[STRATEGY_MODE_PAIR], cfg, trading_on, can_trade, pending_n, today_str, allowed_keys)
    if sig_mode.get(STRATEGY_MODE_SIMILARITY) is not None:
        _handle_similarity_trade(kis, sig_mode[STRATEGY_MODE_SIMILARITY], similarity_pct, cfg, trading_on, can_trade, pending_n, today_str)
    if sig_mode.get(STRATEGY_MODE_INDIVIDUAL) is not None:
        _sig_ind = sig_mode[STRATEGY_MODE_INDIVIDUAL]
        for key in STRATEGY_KEYS:
            sig = _sig_ind.get(key)
            if sig is None:
                continue
            prev, cur, direction = sig
            name = STRATEGY_NAME[key]
            if prev is None:
                logger.info(f"[{name}] 기준값 기록 완료({_fmt_amt(cur)}원) - 이번 체크는 매매 없음")
                continue
            if key not in cfg["enabled"]:
                logger.info(f"[{name}] {prev}→{cur} ({direction}) - 매매 미적용(대시보드 '매매 적용'에서 선택 안 됨)")
                continue
            if direction in ("up", "down") and key not in allowed_keys:
                val = similarity_pct.get(key)
                val_desc = f"{val:.1f}%" if val is not None else "데이터부족"
                logger.info(f"[{name}] {prev}→{cur} ({direction}) - 유사도 임계값 미달"
                            f"(유사율 {val_desc}, 기준 {similarity_threshold*100:.0f}%) - 매매 건너뜀")
                continue
            if not trading_on:
                logger.info(f"[{name}] 자동매매 중지 상태 - 신호는 감지됐으나({prev}→{cur}) 매매 건너뜀")
                continue
            if direction in ("up", "down") and not can_trade:
                logger.warning(f"[{name}] {'미확정 주문 대기 중' if pending_n else '원장 대조 실패/불일치'} - 신규 매매 건너뜀")
                continue
            sell_only = False      # 손실한도 도달 시: 반대 종목 청산만 하고 신규 매수는 하지 않는다(다수결 방식과 동일)
            if direction in ("up", "down") and _total_loss_hit():
                logger.warning(f"[{name}] 전체 일일 손실한도 도달 - 신규 매수 중지(청산만 허용)")
                sell_only = True
            if direction in ("up", "down") and _loss_limit_strategy() > 0:
                pnl = _strategy_pnl(_load_strategy_ledger(), key)
                if pnl <= -_loss_limit_strategy():
                    logger.warning(f"[{name}] 당일 손익 {pnl:,.0f}원 ≤ -{_loss_limit_strategy():,}원 - 신규 매수 중지(청산만 허용)")
                    _set_warning(f"loss:{key}", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
                    sig_k = (today_str, key)
                    if sig_k not in _loss_alerted:
                        _loss_alerted.add(sig_k)
                        notify_alert("warning", f"{name} 전략 당일 손실 한도 도달({pnl:,.0f}원) - 신규 매매 중지")
                    sell_only = True
            if direction in ("up", "down"):
                try:
                    _run_strategy_trade(kis, key, direction, prev, cur, cfg["directions"][key], sell_only=sell_only)
                except Exception as e:
                    # 한 주체의 실패가 다른 주체의 매매를 막지 않도록 개별로 잡는다.
                    logger.error(f"[{name}] 매매 실패: {e}")
                    notify_alert("error", f"{name} 전략 매매 실패: {e}")
            else:
                logger.info(f"[{name}] 순매수 변화 없음({_fmt_amt(cur)}원) - 매매 없음")

    # ⭐ 2026-09-26 신규: "전략5(지수반등)"는 위 매매 방식(1~4) 중 무엇이 선택돼 있어도
    # 항상 병행 실행한다(cfg["idx_momentum_enabled"]로 독립적으로 켜고 끔).
    if idx_due:
        _handle_idx_momentum_trade(kis, index_value, cfg, state, trading_on, can_trade, pending_n, today_str)
    if s5u_due:
        _handle_s5u_trade(kis, index_value, cfg, state, trading_on, can_trade, pending_n, today_str)

    # ⭐ 2026-10-12: 매매 미적용(측정만) 전략은 가상 원장으로 병행 측정한다(공통 간격 기준).
    if global_due:
        _run_virtual_strategies(kis, signals, similarity_pct, cfg_all, allowed_keys, index_value, state, today_str)

    _push_strategy_summary()


DASHBOARD_INVESTOR_REQUEST_URL = DASHBOARD_BASE_URL + "/api/investor_trend/request"
DASHBOARD_INVESTOR_RESULT_URL = DASHBOARD_BASE_URL + "/api/investor_trend/result"
_last_manual_investor_req_id = None   # 같은 요청을 두 번 처리하지 않기 위한 메모리 기록


def handle_manual_investor_trend_request(kis) -> None:
    """
    ⭐ 2026-09-20 신규: 대시보드 "현재 개인매매 현황" 버튼 처리.
    대시보드가 pending 요청을 남겨두면(GET /api/investor_trend/request) 지금 바로
    코스피 개인 순매수를 조회해서 결과를 돌려준다(POST /api/investor_trend/result).

    ⚠️ 조회 전용이다 - 매매를 하지 않고, intraday_trend_state.json(자동 체크 기준값
    last_value/prev_value/direction/last_check_ts)도 절대 건드리지 않는다. 그래야
    버튼을 눌러도 다음 자동 체크의 증가/감소 판단이 어긋나지 않는다.
    06:59~09:11(대시보드 스킵 구간)은 주문/체결확인 API와 경합하지 않도록 조회하지 않고
    사유만 돌려준다.
    """
    global _last_manual_investor_req_id
    if _dashboard_recently_failed("investor_request"):         # ⭐ v5.27: 대시보드 hang 시 2초 폴링마다 메인 루프를 막지 않는다
        return
    try:
        resp = requests.get(DASHBOARD_INVESTOR_REQUEST_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=2)
        resp.raise_for_status()
        info = resp.json()
    except Exception:
        _mark_dashboard_failed("investor_request")
        return  # 대시보드 미기동/일시 오류 - 쿨다운(10초) 뒤 다음 폴링에서 재시도
    if not info.get("pending"):
        return
    req_id = info.get("request_id")
    if req_id is not None and req_id == _last_manual_investor_req_id:
        return  # 결과 전송이 실패해 pending이 남아 있어도 API를 반복 호출하지 않음
    _last_manual_investor_req_id = req_id

    now = datetime.now(KST)
    payload = {"request_id": req_id}
    if _in_dashboard_skip_window(now.strftime("%H:%M")):
        payload.update({"ok": False, "message": "06:59~09:11은 매매 준비 구간이라 조회하지 않습니다"})
    else:
        try:
            trend = get_investor_trend_market(kis, INTRADAY_TREND_MARKET_CODE)
            if trend.get("prsn_ntby_amt") is None:
                raise ValueError("개인 순매수 값이 응답에 없음")
            state = _load_intraday_state()
            same_day = state.get("date") == now.date().isoformat()
            vals = {}
            baseline_time = None
            for k in STRATEGY_KEYS:
                st = state["strategies"][k]
                vals[k] = {
                    "value": _trend_val(trend, k),
                    "baseline_value": st.get("last_value") if same_day else None,
                }
                if same_day and baseline_time is None:
                    baseline_time = st.get("last_checked_slot")
            payload.update({
                "ok": True,
                "values": vals,
                "baseline_time": baseline_time,
                "fetched_at": now.strftime("%H:%M:%S"),
            })
            logger.info("[투자주체매매동향][수동조회] 코스피 순매수 누적금액 - "
                        + ", ".join(f"{STRATEGY_NAME[k]} {_fmt_amt(vals[k]['value'])}원" for k in STRATEGY_KEYS))
        except Exception as e:
            logger.error(f"[투자주체매매동향][수동조회] 조회 실패: {e}")
            payload.update({"ok": False, "message": str(e)[:200]})
    try:
        requests.post(DASHBOARD_INVESTOR_RESULT_URL, json=payload,
                      headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
    except Exception as e:
        logger.warning(f"[개인매매동향][수동조회] 결과 전송 실패: {e}")


def _settle_ledger_after_liquidation(outcomes: dict) -> None:
    """15:25 계좌 전량청산 결과를 투자주체별 원장에 정산한다.
    outcomes: {"inverse": (성공여부, sell_all result), "kospi200": (...)}
    체결이 확인된 종목만 정산한다(미확인이면 원장 유지 - 다음 루프 재시도 때 정산).
    계좌가 그 종목 보유가 없었는데 원장에만 수량이 남아 있으면(수동 매도 등) 손익 없이 정리한다."""
    ledger = _load_strategy_ledger()
    for sym_key, (ok, res) in outcomes.items():
        if res.get("unsold"):      # 일부만 팔림: 판 만큼만 원장에 반영하고 나머지는 남긴다
            price = res.get("price") or _liq_price_hint.get(sym_key) or _last_prices.get(sym_key)
            left = int(res.get("qty") or 0)
            for key in ALL_LEDGER_KEYS:
                q = min(left, ledger["strategies"][key][sym_key]["qty"])
                if q <= 0:
                    continue
                if price:
                    _ledger_sell(ledger, key, sym_key, q, price)
                else:
                    _ledger_drop(ledger, key, sym_key, q)
                left -= q
            _liq_price_hint.pop(sym_key, None)
            (ledger.get("liq") or {}).pop(sym_key, None)      # 같은 주문을 두 번 반영하지 않는다
            continue
        if not ok or not res.get("filled", True):
            continue
        # 이전 시도에서 낸 청산 주문(미확인 후 체결)이 있었는지. 없는데 이번에도 팔 게 없었다면 수동 매도 등으로 이미 비어 있던 것이다.
        _had_prior_liq = sym_key in _liq_price_hint or sym_key in (ledger.get("liq") or {})
        # 이번 시도에서 실제 매도한 게 있으면 그 체결가, 없으면(이전 시도 미확인 후 체결된 경우) 그때 안 가격 → 마지막 가격 순
        price = (res.get("price") if int(res.get("qty") or 0) > 0 else None) \
            or _liq_price_hint.get(sym_key) or _last_prices.get(sym_key)
        for key in ALL_LEDGER_KEYS:
            pos = ledger["strategies"][key][sym_key]
            if pos["qty"] <= 0:
                continue
            if int(res.get("qty") or 0) <= 0 and not _had_prior_liq:
                logger.warning(f"[원장] {STRATEGY_NAME[key]} {sym_key} {pos['qty']}주 - 계좌에 보유가 없고 이전 청산 주문 기록도 없어(수동 매도 등) 손익 없이 정리")
                _ledger_drop(ledger, key, sym_key)
                continue
            if price:
                if int(res.get("qty") or 0) <= 0:
                    logger.warning(f"[원장] {STRATEGY_NAME[key]} {sym_key} {pos['qty']}주 - 이번엔 매도할 보유가 없어 마지막 알려진 가격({price:,.0f})으로 정산")
                _ledger_sell(ledger, key, sym_key, pos["qty"], price)
                _last_prices[sym_key] = price
            else:
                logger.warning(f"[원장] {STRATEGY_NAME[key]} {sym_key} {pos['qty']}주 - 체결가를 알 수 없어 손익 없이 정리")
            _ledger_drop(ledger, key, sym_key)
        _liq_price_hint.pop(sym_key, None)
        (ledger.get("liq") or {}).pop(sym_key, None)
    if all(ok and res.get("filled", True) for ok, res in outcomes.values()):
        # ⭐ v5.27: 전량 매도가 끝났으니 남은 미확정 '매도' 추적은 의미 없지만, 미확정 '매수'는 나중에 체결되면 오버나이트로 남으므로
        # 지운다면 _unresolved_buy_exists()(청산 완료 표시 보류 판단)가 무력화된다 → 매수 건만 남겨 다음 루프에서 정산·재청산한다.
        ledger["pending"] = [p for p in (ledger.get("pending") or []) if p.get("side") == "buy"]
        _set_warning("recon", None)
        _set_warning("pending", None)
        _unsure_sells.clear()
        _unsure_save()
    _save_strategy_ledger(ledger)


def _liq_unsold(sym_key: str, res: dict) -> int:
    """매도가능수량 부족으로 이번 청산에서 못 판 원장 수량(체결 확인된 경우만)."""
    locked = int(res.get("locked") or 0)
    if locked <= 0 or not res.get("filled") or DRY_RUN:
        return 0
    led = _load_strategy_ledger()
    total = sum(led["strategies"][k][sym_key]["qty"] for k in ALL_LEDGER_KEYS)
    return max(0, min(locked, total - int(res.get("qty") or 0)))


def _liquidate_symbol(kis, symbol: str, sym_key: str, label: str):
    """종목 하나를 전량 시장가 청산한다. (성공여부, result)를 돌려준다.
    ⭐ 이전에 낸 청산 주문이 아직 체결 대기 중이면(동시호가 15:30 체결 등) 다시 주문하지 않고 그 주문의 체결을
    확인해 실제 평균체결가를 정산에 쓴다. 주문 후 LIQ_RESUBMIT_AFTER_SEC이 지나도 미체결이면 잔고를 확인해 재제출한다."""
    res: dict = {}
    if not DRY_RUN:
        ledger = _load_strategy_ledger()
        rec = (ledger.get("liq") or {}).get(sym_key)
        if rec:
            age = time.time() - float(rec.get("ts") or 0)
            try:
                r = kis.check_order_filled(rec["odno"], retries=1)
            except Exception as e:
                r = None
                logger.warning(f"[{label}] 청산 주문 {rec['odno']} 조회 실패: {e}")
            if r and r.get("filled"):
                res.update({"qty": int(r.get("filled_qty") or rec.get("qty") or 0),
                            "price": r.get("avg_price") or rec.get("price"), "filled": True,
                            "locked": int(rec.get("locked") or 0)})
                logger.info(f"[{label}] 이전 청산 주문 {rec['odno']} 체결 확인({res['qty']}주 @ {res['price']})")
                res["unsold"] = _liq_unsold(sym_key, res)
                return not res["unsold"], res
            if r and r.get("closed"):
                # ⭐ 패치: 취소/거부로 끝난 청산 주문은 기다려도 체결되지 않는다 - 잔고를 다시 확인해 바로 재제출
                logger.warning(f"[{label}] 청산 주문 {rec['odno']} 취소/거부로 종료(체결 {r.get('filled_qty')}주) - 잔고 확인 후 재제출")
                ledger["liq"].pop(sym_key, None)
                _save_strategy_ledger(ledger)
            elif age < LIQ_RESUBMIT_AFTER_SEC:
                logger.info(f"[{label}] 청산 주문 {rec['odno']} 체결 대기 중({int(age)}초) - 재제출 안 함")
                res.update({"qty": int(rec.get("qty") or 0), "price": rec.get("price"), "filled": False})
                return False, res
            else:
                logger.warning(f"[{label}] 청산 주문 {rec['odno']} {int(age)}초 경과 미체결 - 잔고 확인 후 재제출")
                ledger["liq"].pop(sym_key, None)
                _save_strategy_ledger(ledger)
    liq_max_qty = None
    if LIQUIDATE_LEDGER_ONLY and not DRY_RUN:
        _led = _load_strategy_ledger()
        liq_max_qty = sum(_led["strategies"][k][sym_key]["qty"] for k in ALL_LEDGER_KEYS)
    ok = sell_all(kis, symbol, label, tag="[종가청산]", result=res, max_qty=liq_max_qty,
                  fill_timeout_sec=LIQ_FILL_WAIT_SEC)
    if not ok and res.get("odno") and int(res.get("qty") or 0) > 0 and not DRY_RUN:
        ledger = _load_strategy_ledger()
        ledger.setdefault("liq", {})[sym_key] = {"odno": res["odno"], "qty": int(res["qty"]),
                                                 "price": res.get("price"), "ts": time.time(),
                                                 "locked": int(res.get("locked") or 0)}
        _save_strategy_ledger(ledger)
        if res.get("price"):
            _liq_price_hint[sym_key] = res["price"]
    if ok:
        res["unsold"] = _liq_unsold(sym_key, res)
        if res["unsold"]:
            logger.warning(f"[{label}] {symbol} {res['unsold']}주는 매도가능수량 부족으로 남음 - 다음 루프에서 재시도")
            ok = False
    return ok, res


_liq_giveup_fail = {}                 # day -> (연속 실패 횟수, 다음 시도 가능 time.time())


def _liquidation_giveup_check(today: date) -> None:
    """청산 재시도 상한(INTRADAY_LIQ_RETRY_END_TIME) 이후: 당일 청산 완료 기록이 없고 원장에 보유가 남아 있으면
    장 마감 후 반복 주문 대신 알림만 하루 1회 보낸다(수동 확인 필요).
    ⭐ v5.25: 점검이 끝난 뒤에만 당일 완료로 표시한다(점검 중 예외가 나면 30초 뒤 재시도, 3회 연속이면 점검 불가 알림 1회).
    원장 잔량뿐 아니라 미확정 매수 잔량과 접수 불명 매수도 알림에 포함한다."""
    day = today.isoformat()
    if day in _liq_giveup_alerted:
        return
    fails, next_ok = _liq_giveup_fail.get(day, (0, 0.0))
    if time.time() < next_ok:
        return
    try:
        if _load_intraday_state().get("final_sell_done_date") == day:
            _liq_giveup_alerted.add(day)
            return
        ledger = _load_strategy_ledger(day, strict=True)
        left = sum(ledger["strategies"][k][sk]["qty"] for k in ALL_LEDGER_KEYS for sk in ("kospi200", "inverse"))
        pend_buy = sum(max(0, int(p.get("qty") or 0) - int(p.get("recorded") or 0))
                       for p in (ledger.get("pending") or []) if p.get("side") == "buy")
        with _ambig_lock:
            ambig = {sym: int(r.get("qty") or 0) for sym, r in _ambig_buys.items()}
        if left > 0 or pend_buy > 0 or ambig:
            parts = []
            if left > 0:
                parts.append(f"원장 잔여 {left}주")
            if pend_buy > 0:
                parts.append(f"미확정 매수 잔량 {pend_buy}주")
            if ambig:
                parts.append("접수 불명 매수 " + ", ".join(f"{sym} {q}주" for sym, q in ambig.items()))
            msg = f"종가 전량청산 미완료({' / '.join(parts)}) - 장 마감 후 자동 재시도 중단, 계좌 수동 확인 필요"
            logger.error(f"[투자주체매매동향] {msg}")
            notify_alert("error", msg)
        _liq_giveup_alerted.add(day)         # ⭐ v5.25: 점검(및 알림)이 끝난 뒤에만 완료 표시
        _liq_giveup_fail.pop(day, None)
    except Exception as e:
        fails += 1
        _liq_giveup_fail[day] = (fails, time.time() + 30)
        logger.warning(f"[투자주체매매동향] 청산 미완료 점검 실패({fails}회 연속, 30초 뒤 재시도): {e}")
        if fails == 3:
            notify_alert("error", f"종가 청산 미완료 점검이 3회 연속 실패({str(e)[:80]}) - 계좌 잔고 수동 확인 필요")


def intraday_final_liquidation(kis) -> None:
    """INTRADAY_FINAL_SELL_TIME(15:25)부터 그날 보유 중인 인버스/KODEX200 전량을
    시장가로 매도한다(계좌 전체 - 세 전략 몫 전부). final_sell_done_date로 하루 1회만 실행되도록
    보장한다. 청산 체결가로 투자주체별 원장을 정산해 당일 실현손익을 확정한다.
    체결이 15:30 동시호가로 미뤄져 이번 루프에서 미확인이면 다음 루프에서 같은 주문을 다시 내지 않고
    그 주문의 체결/평균가를 확인한다(_liquidate_symbol)."""
    state = _load_intraday_state()
    today_str = datetime.now(KST).date().isoformat()
    try:
        _virtual_liquidate(kis)
        if state.get("final_sell_done_date") == today_str:
            _push_strategy_summary()
    except Exception as e:
        logger.warning(f"[가상매매] 가상 청산 실패(무시): {e}")
    if state.get("final_sell_done_date") == today_str:
        return
    if DRY_RUN and datetime.now(KST).strftime("%H:%M:%S") < CLOSE_PRICE_HMS:
        return                          # 모의(DRY_RUN)도 종가로 청산

    logger.info(f"[투자주체매매동향] {INTRADAY_FINAL_SELL_TIME} 전량 시장가 매도(당일 청산)")
    try:
        left = _settle_pending_orders(kis)      # 미확정 주문을 먼저 원장에 반영(실패해도 청산은 진행)
        if left:
            notify_alert("warning", f"종가청산 시점에 미확정 주문 {left}건 남음 - 장 마감 후 잔고 확인 필요")
    except Exception as e:
        logger.warning(f"[원장] 청산 전 미확정 주문 정산 실패(무시): {e}")
    def _liq_safe(symbol, sym_key, label):
        # 한 종목 청산이 예외로 실패해도 다른 종목 청산은 계속 진행(다음 루프에서 재시도)
        try:
            return _liquidate_symbol(kis, symbol, sym_key, label)
        except Exception as e:
            logger.error(f"[{label}] 청산 예외(다음 루프 재시도): {e}\n{traceback.format_exc()}")
            notify_alert("error", f"{label} 청산 예외: {str(e)[:100]}")
            return False, {"qty": 0, "price": None, "filled": False}
    ok_inv, res_inv = _liq_safe(INVERSE_SYMBOL, "inverse", "장중-종가전청산-인버스")
    ok_k200, res_k200 = _liq_safe(KOSPI200_SYMBOL, "kospi200", "장중-종가전청산-KODEX200")
    try:
        _settle_ledger_after_liquidation({"inverse": (ok_inv, res_inv), "kospi200": (ok_k200, res_k200)})
        _push_strategy_summary()
    except Exception as e:
        logger.error(f"[원장] 종가청산 정산 실패(매매에는 영향 없음): {e}")
    if not LIQUIDATE_LEDGER_ONLY and not DRY_RUN:
        _ambig_release_sold(kis, [(INVERSE_SYMBOL, ok_inv), (KOSPI200_SYMBOL, ok_k200)])
    if ok_inv and ok_k200 and _unresolved_buy_exists(kis):
        # ⭐ 패치: 미확정/접수 여부 불명 매수가 남아 있으면 나중에 체결돼 오버나이트로 남을 수 있다.
        # 완료 표시를 보류해 다음 루프에서 정산·재청산을 계속한다(INTRADAY_LIQ_RETRY_END_TIME 이후엔 미완료 알림).
        logger.warning("[투자주체매매동향] 전량청산은 끝났지만 미확정/불명 매수가 남아 있어 완료 표시 보류 - 다음 루프에서 재확인")
    elif ok_inv and ok_k200:
        if state.get("date") != today_str:
            state = _new_intraday_state(today_str, today_str)
        else:
            state["final_sell_done_date"] = today_str
        _save_intraday_state(state)
    else:
        logger.warning("[투자주체매매동향] 전량청산 일부 미완료 - 다음 루프에서 확인/재시도")


def _atomic_write_json(path: str, data, fsync: bool = False, **json_kwargs) -> None:
    """
    ⭐ 2026-08-01: basis_signal.py에 추가한 것과 동일한 이유 - json.dump를
    직접 쓰면 쓰는 도중 프로세스가 죽었을 때(폰 재부팅/Termux 강제종료 등)
    파일이 잘린 채로 남을 수 있다. 임시파일 + os.replace()로 원자적 교체.
    ⭐ 2026-08-08 수정: fsync=True면 rename 전 강제 디스크 기록. executed_today_state.json
    처럼 손상 시 중복 주문이 발생할 수 있는 파일에는 반드시 fsync=True로 호출할 것.
    """
    dir_ = os.path.dirname(path) or "."
    fd, tmp_path = tempfile.mkstemp(dir=dir_, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, **json_kwargs)
            if fsync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise




def _acquire_wake_lock():
    """
    ⭐ 2026-08-03: _sleep_until_match_time()의 절전 감지 알림이 "termux-wake-lock
    확인 필요"라고 안내만 할 뿐, 이 코드베이스 어디에서도 실제로 termux-wake-lock을
    실행한 적이 없었다(사용자가 수동으로 미리 실행해뒀는지에 전적으로 의존). 실제
    사고 사례(09:00 매수가 안드로이드 절전으로 09:08에야 체결)를 줄이기 위해
    프로그램 시작 시 직접 걸어준다. 실패해도(Termux:API 미설치 등) 프로그램은
    계속 진행하되 명확히 경고한다 - 이 경우 배터리 최적화 예외 설정 등 다른
    방법을 병행해야 한다.
    """
    try:
        result = os.system("termux-wake-lock")
        if result == 0:
            logger.info("✅ termux-wake-lock 획득 완료 (안드로이드 절전으로부터 프로세스 보호)")
        else:
            logger.warning(
                f"termux-wake-lock 실행됐으나 반환코드 비정상({result}) - 절전 방지가 "
                f"실제로 걸렸는지 확인 필요(Termux:API 앱 설치 여부 등)"
            )
    except Exception as e:
        logger.warning(
            f"termux-wake-lock 실행 실패(무시하고 계속 진행): {e} - "
            f"Termux:API 앱 설치 여부와 안드로이드 배터리 최적화 예외 설정을 수동으로 확인할 것"
        )


def is_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    if d.strftime("%Y-%m-%d") in EXTRA_HOLIDAYS:
        return False
    return True


def _check_holiday_list_year_coverage(today: date) -> None:
    """
    ⭐ 2026-08-06 신규: EXTRA_HOLIDAYS는 매년 손으로 갱신해야 하는 하드코딩
    목록이다(바로 위 EXTRA_HOLIDAYS 선언부의 "특히 매년 12월경... 갱신할 것"
    주석 참조). 갱신을 깜빡하면 is_trading_day()는 아무 경고 없이 공휴일에도
    True를 반환해 매매를 시도한다 - KIS가 결국 거부하겠지만 그 전까지
    불필요한 재시도/알림 소음이 생기고, 최악의 경우 휴장일 직전/직후 값을
    그날 데이터로 오인할 여지도 있다.

    프로그램 시작 시 1회만 확인한다:
      ① 올해 날짜가 목록에 하나도 없으면 → 즉시 error 알림(카카오까지 감).
      ② 11월 이후인데 내년 날짜가 아직 없으면 → warning 알림(연말 갱신 리마인더).
    """
    try:
        years_in_list = {d.split("-")[0] for d in EXTRA_HOLIDAYS}
        this_year = str(today.year)
        if this_year not in years_in_list:
            msg = (
                f"EXTRA_HOLIDAYS(공휴일 목록)에 {this_year}년 날짜가 하나도 없습니다 - "
                f"목록이 갱신 안 됐을 가능성이 큽니다. 공휴일에도 매매를 시도할 수 있으니 "
                f"main_trading.py의 EXTRA_HOLIDAYS를 확인해주세요."
            )
            logger.error(msg)
            notify_alert("error", msg)
            return  # 올해 자체가 없으면 내년 체크는 지금 의미가 없으므로 생략

        if today.month >= 11:
            next_year = str(today.year + 1)
            if next_year not in years_in_list:
                msg = (
                    f"EXTRA_HOLIDAYS(공휴일 목록)에 {next_year}년 날짜가 아직 없습니다 - "
                    f"연말이니 KRX {next_year}년 휴장일 공지를 확인해서 미리 갱신해두세요."
                )
                logger.warning(msg)
                notify_alert("warning", msg)
    except Exception as e:
        # 이 체크 자체의 실패가 매매 시작을 막아서는 안 된다.
        logger.debug(f"공휴일 목록 연도 커버리지 확인 실패 (무시): {e}")


def _build_mode_desc() -> str:
    """
    로그/대시보드에 표시할 현재 매매 모드 설명 문자열을 만든다.
    ⭐ 2026-09-17 신규: 매매수량/매매간격/자동매매 시작·중지가 이제 대시보드에서
    실시간으로 바뀔 수 있으므로, main() 시작 시 한 번만 만들어 두던 고정
    문자열(mode_desc) 대신 호출될 때마다 최신 값을 반영하도록 함수로 뺐다.
    get_trade_qty()/get_trading_enabled()는 모두 자체
    TTL 캐시가 있어서, 이 함수를 로그 하트비트마다(240초) 불러도 매번 대시보드에
    HTTP 요청이 나가지는 않는다.
    """
    inverse_qty = get_trade_qty(INVERSE_SYMBOL)
    kospi200_qty = get_trade_qty(KOSPI200_SYMBOL)
    _per_n = len(_trade_qty_cache.get("per") or {})          # ⭐ 2026-11-01: 전략별 개별 수량이 있으면 표시(일괄값과 다른 수량으로 매매하는 전략이 있다는 뜻)
    enabled = get_trading_enabled()
    status_str = "가동중" if enabled else "⏸중지됨"
    check_interval_sec = get_check_interval()
    start_time = get_intraday_start_time()
    cfg = get_strategy_settings()
    if cfg["enabled"]:
        parts = []
        for k in cfg["enabled"]:
            if cfg["directions"][k] == TRADE_DIRECTION_FOLLOW:
                parts.append(f"{STRATEGY_NAME[k]}: 증가 KODEX200/감소 인버스")
            else:
                parts.append(f"{STRATEGY_NAME[k]}: 증가 인버스/감소 KODEX200")
        dir_str = " · ".join(parts) + f" (일괄 KODEX200 {kospi200_qty}주, 인버스 {inverse_qty}주" + (f", 전략별 개별 {_per_n}개" if _per_n else "") + ")"
    else:
        dir_str = "매매 적용 주체 없음(측정만)"
    _mode_short = {STRATEGY_MODE_INDIVIDUAL: "개별", STRATEGY_MODE_CONSENSUS: "다수결", STRATEGY_MODE_PAIR: "2개조합",
                   STRATEGY_MODE_SIMILARITY: "유사도최고", STRATEGY_MODE_IDX_MOMENTUM: "지수반등",
                   STRATEGY_MODE_B8B: "B8b", STRATEGY_MODE_A10B: f"A10b(I={cfg.get('a10b_interval_min', A10B_INTERVAL_MIN)}분)",
                   STRATEGY_MODE_S4: "S4(60/30/0.50)", STRATEGY_MODE_S5U: "S5U",
                   STRATEGY_MODE_S15: "조합4개(3′·7·8·A1)",
                   STRATEGY_MODE_AMOM: "A모멘텀전환",
                   STRATEGY_MODE_A8: f"A8(I={cfg.get('a8_interval_min', A8_INTERVAL_MIN)} H10)",
                   STRATEGY_MODE_A7A: f"A7a(I={cfg.get('a7a_interval_min', A7A_INTERVAL_MIN)} 개인반전·H12)",
                   STRATEGY_MODE_VH9: f"V-H9(I={cfg.get('vh9_interval_min', V_INTERVAL_MIN)} 개인반전)",
                   STRATEGY_MODE_VH11: f"V-H11(I={cfg.get('vh11_interval_min', V_INTERVAL_MIN)} 개인반전)"}
    for _vk, _vs in V_VARIANTS.items():                 # 2026-10-24 신규 7종
        _mode_short.setdefault(_vk, f"{_vs['short']}(I={cfg.get(f'{_vk}_interval_min', _vs['interval'])})")
    _modes_txt = "+".join(_mode_short.get(m, str(m)) for m in (cfg.get("modes") or [])) or "없음"
    return (f"코스피 투자주체 매매동향 장중 전략[{status_str}]({start_time}~{INTRADAY_END_TIME}, "
            f"체크간격 {check_interval_sec}초, 매매방식 {_modes_txt}, "
            f"{dir_str}, "
            f"{INTRADAY_FINAL_SELL_TIME} 전량청산)")


# ---------------------------------------------------------------
# ⭐ 2026-10-18 신규: 전략별 최적값 계산(strategy_params.py) 연동.
#   - 장 종료 후(15:45 이후, 휴장일/저녁 포함) 이력 파일(intraday_similarity_history_*)이 늘었으면 백그라운드 스레드에서
#     모든 전략의 시작시각/파라미터 격자를 과거 표본으로 시뮬레이션해 strategy_optimal.json 에 저장한다.
#   - 장중(08:30~15:45, 거래일)에는 돌지 않는다 → 계산 중 값이 바뀌어 매매 도중 설정이 흔들리거나 CPU/API 를 다투지 않는다.
#   - 전략별 "최적값 사용" 스위치(strategy_params.json 의 use_optimal / 대시보드 strategy_params)가 ON 인 전략만 다음 거래일부터
#     그 값을 쓴다. OFF 면 수동값/기본값 그대로(최적값은 참고용으로 계속 갱신).
# ---------------------------------------------------------------
OPTIMIZER_ENABLED = True
OPTIMIZER_AFTER = "15:45"          # 거래일에는 이 시각 이후에만 계산
OPTIMIZER_CHECK_SEC = 300          # 자료 증가 여부 확인 주기(파일 크기만 봄)
DASHBOARD_STRATEGY_OPTIMAL_URL = DASHBOARD_BASE_URL + "/api/strategy_optimal"
DASHBOARD_OPTIMAL_REQUEST_URL = DASHBOARD_BASE_URL + "/api/strategy_optimal/request"     # GET: 대시보드의 수동 최적화 요청 확인
DASHBOARD_OPTIMAL_STATUS_URL = DASHBOARD_BASE_URL + "/api/strategy_optimal/status"       # POST: 진행 상태 보고
OPTIMIZER_MANUAL_POLL_SEC = 5
# ⭐ v5.23: True면 장중(OPTIMIZER_AFTER 이전)의 수동 최적화 요청을 거부한다. 최적화는 순수 파이썬 CPU 작업이라 같은 프로세스의
# 스레드로 돌면 주문 제출/체결폴링/2초 루프가 지연될 수 있다. 장중에도 돌리려면 False.
OPTIMIZER_MANUAL_BLOCK_MARKET_HOURS = True


def _optimizer_after(day: date) -> str:
    """최적화 시작 허용 시각(HH:MM). 개장 순연일(수능일)이면 그만큼 뒤로 민다."""
    return _shift_hhmm(OPTIMIZER_AFTER, _open_shift_sec(day.isoformat()))
_opt_state = {"last_check": 0.0, "last_sig_tried": None}


def _optimizer_load_day(date_str: str) -> list:
    """최적화용 읽기 전용 이력 로더(파일을 만들거나 고치지 않는다)."""
    doc = _read_similarity_journal(_similarity_journal_path(date_str), date_str)
    if doc and doc.get("points"):
        return doc["points"]
    path = _similarity_history_path(date_str)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw.get("points"), list):
            return raw["points"]
    return []


def _sp_env() -> dict:
    """최적화에 넘길 환경. 대시보드 조회가 섞이므로 반드시 메인 스레드에서 만든다."""
    raw = _get_strategy_settings_raw()
    cfg = get_strategy_settings()
    period = get_similarity_period()
    minutes = int(period.get("minutes") or 0) if period.get("mode") == "custom" else 0
    gs = get_intraday_start_time()
    iv = lambda k: int(raw.get(k) or 0)
    _sp.configure(defaults={
        "individual":   {"start_time": gs, "params": {"interval_min": iv("interval_min_individual")}},
        "consensus":    {"start_time": gs, "params": {"interval_min": iv("interval_min_consensus")}},
        "pair":         {"start_time": gs, "params": {"interval_min": iv("interval_min_pair")}},
        "similarity":   {"start_time": gs, "params": {"interval_min": iv("interval_min_similarity"),
                                                      "leader_threshold": raw.get("similarity_leader_threshold", SIMILARITY_LEADER_THRESHOLD_DEFAULT)}},
        "idx_momentum": {"start_time": gs, "params": {"interval_min": iv("interval_min_idx_momentum"),
                                                      "entry_pct": raw.get("idx_momentum_entry_pct", IDX_MOMENTUM_ENTRY_PCT_DEFAULT),
                                                      "exit_pct": raw.get("idx_momentum_exit_pct", IDX_MOMENTUM_EXIT_PCT_DEFAULT)}},
        "b8b":          {"start_time": B8B_FIRST_EVAL[:5], "params": {"interval_min": raw.get("b8b_interval_min", B8B_INTERVAL_MIN),
                                                                       "edge": raw.get("b8b_edge", B8B_EDGE),
                                                                       "min_votes": raw.get("b8b_min_votes", B8B_MIN_VOTES)}},
        "a10b":         {"start_time": A10B_FIRST_EVAL[:5], "params": {"interval_min": raw.get("a10b_interval_min", A10B_INTERVAL_MIN),
                                                                        "tol": raw.get("a10b_tol", A10B_TOL),
                                                                        "min_votes": raw.get("a10b_min_votes", A10B_MIN_VOTES)}},
        "s4":           {"start_time": S4_FIRST_EVAL[:5], "params": {"interval_min": raw.get("s4_interval_min", S4_INTERVAL_MIN),
                                                                      "window_min": raw.get("s4_window_min", S4_WINDOW_MIN),
                                                                      "threshold": raw.get("s4_threshold", S4_THRESHOLD)}},
        "a8":           {"start_time": A8_FIRST_EVAL[:5], "params": {"interval_min": raw.get("a8_interval_min", A8_INTERVAL_MIN),
                                                                     "stop_pct": raw.get("a8_stop_pct", A8_STOP_PCT)}},
        "a7a":          {"start_time": A7A_FIRST_EVAL[:5], "params": {"interval_min": raw.get("a7a_interval_min", A7A_INTERVAL_MIN)}},
        "vh9":          {"start_time": V_FIRST_EVAL[:5], "params": {"interval_min": raw.get("vh9_interval_min", V_INTERVAL_MIN)}},
        "vh11":         {"start_time": V_FIRST_EVAL[:5], "params": {"interval_min": raw.get("vh11_interval_min", V_INTERVAL_MIN)}},
        **{_vk: {"start_time": _vs["first_eval"][:5],
                 "params": {"interval_min": raw.get(f"{_vk}_interval_min", _vs["interval"]),
                            **({"window_min": raw.get(f"{_vk}_window_min", _vs["window"]),
                                "threshold": raw.get(f"{_vk}_threshold", _vs["threshold"])} if "window" in _vs else {})}}
           for _vk, _vs in V_VARIANTS.items() if _vk not in (VH9_KEY, VH11_KEY)},
        "s5u":          {"start_time": gs, "params": {"interval_min": iv("interval_min_s5u"),
                                                     "entry_pct": raw.get("s5u_entry_pct", S5U_ENTRY_PCT_DEFAULT),
                                                     "exit_pct": raw.get("s5u_exit_pct", S5U_EXIT_PCT_DEFAULT),
                                                     "stop_pct": raw.get("s5u_stop_pct", S5U_STOP_PCT_DEFAULT)}},
    })
    return {"secs": _secs,
            "signals": {"b8b": _b8b_signal, "a10b": _a10b_signal, "s4": _s4_signal},
            "compute_sim": _compute_investor_similarity, "select_top": _select_similarity_top_key,
            "strategy_keys": STRATEGY_KEYS, "voter_keys": VOTER_KEYS, "cfg": cfg, "fee": TRADE_FEE_RATE,
            "common_interval_min": max(1, int(get_check_interval() / 60.0 + 0.5)),
            "period_minutes": minutes, "s5u_rearm": S5U_REARM_AFTER_EXIT, "gap_hold": B8B_GAP_HOLD_SEC, "slot_lag": B8B_SLOT_LAG_SEC,
            "last_entry": {"b8b": B8B_LAST_EVAL, "a10b": A10B_LAST_EVAL, "s4": S4_LAST_ENTRY},
            "v_variants": V_VARIANTS, "g_signal": _g_signal, "xf_overlay": _xf_overlay, "open_shift": _open_shift_sec, "v_slot_lag": V_SLOT_LAG_SEC,   # ⭐ vslot 시뮬레이터(_sim_v)용
            "is_trading_day": is_trading_day, "load_day": _optimizer_load_day, "directory": DAY_DIR}


def _push_strategy_optimal() -> None:
    """대시보드 표시용: 전략별 적용 설정/최적값/현재설정 대비 성과. 실패해도 무시."""
    if _sp is None or _dashboard_recently_failed("strategy_optimal"):
        return
    try:
        requests.post(DASHBOARD_STRATEGY_OPTIMAL_URL, json=_sp.snapshot(), headers=_DASHBOARD_AUTH_HEADERS, timeout=5)
    except Exception as e:
        _mark_dashboard_failed("strategy_optimal")
        logger.debug(f"[최적화] 대시보드 전송 실패(무시): {e}")


def _optimizer_body(env: dict) -> None:
    try:
        _sp.run_optimization(env)
    finally:
        _push_strategy_optimal()


def _post_optimal_status(req_id, status: str, message: str = "") -> None:
    try:
        requests.post(DASHBOARD_OPTIMAL_STATUS_URL, json={"request_id": req_id, "status": status, "message": message},
                      headers=_DASHBOARD_AUTH_HEADERS, timeout=3)
    except Exception as e:
        logger.debug(f"[최적화] 상태 보고 실패(무시): {e}")


def _optimizer_manual_body(env: dict, req_id, max_days: int) -> None:
    """⭐ 2026-10-18: 대시보드 \"과거 자료로 최적화 계산\" 버튼 처리(장중에도 실행 가능, 별도 스레드)."""
    try:
        ok = _sp.run_optimization(env, max_days=max_days)
        _push_strategy_optimal()
        opt = _sp.load_optimal()
        if ok:
            _post_optimal_status(req_id, "done", f"완료 - {opt.get('n_days')}거래일 기준(" + (f"최근 {max_days}일" if max_days else "전체") + ")")
        elif _sp.is_running():
            _post_optimal_status(req_id, "error", "이미 최적화 계산 중입니다 - 끝난 뒤 다시 눌러 주세요")
        else:
            _post_optimal_status(req_id, "error", "계산 실패(봇 로그 확인)")
    except Exception as e:
        logger.error(f"[최적화] 수동 계산 실패: {e}")
        _post_optimal_status(req_id, "error", f"실패: {e}")


def _optimizer_manual_check() -> None:
    now_t = time.time()
    if now_t - _opt_state.get("manual_ts", 0.0) < OPTIMIZER_MANUAL_POLL_SEC:
        return
    _opt_state["manual_ts"] = now_t
    if _dashboard_recently_failed("optimal_request"):      # ⭐ v5.26: 대시보드 장애 시 매 폴링마다 메인 루프를 막지 않는다
        return
    try:
        resp = requests.get(DASHBOARD_OPTIMAL_REQUEST_URL, headers=_DASHBOARD_AUTH_HEADERS, timeout=2)
        resp.raise_for_status()
        info = resp.json()
    except Exception:
        _mark_dashboard_failed("optimal_request")
        return
    if not info.get("pending"):
        return
    rid = info.get("request_id")
    if rid is not None and rid == _opt_state.get("manual_req_id"):
        return
    _opt_state["manual_req_id"] = rid
    _kst_now = datetime.now(KST)
    if (OPTIMIZER_MANUAL_BLOCK_MARKET_HOURS and is_trading_day(_kst_now.date())
            and "08:30" <= _kst_now.strftime("%H:%M") < _optimizer_after(_kst_now.date())):
        logger.info("[최적화] 장중 수동 요청 거부(주문 지연 방지) - 장 종료 후 다시 요청하세요")
        _post_optimal_status(rid, "error", f"장중({_optimizer_after(_kst_now.date())} 이전)에는 계산하지 않습니다 - 장 종료 후 다시 눌러 주세요")
        return
    if _sp.is_running():
        _post_optimal_status(rid, "error", "이미 최적화 계산 중입니다 - 끝난 뒤 다시 눌러 주세요")
        return
    try:
        max_days = max(0, int(info.get("max_days") or 0))
    except (TypeError, ValueError):
        max_days = 0
    logger.info(f"[최적화] 대시보드 수동 요청 - 과거 자료로 다시 계산합니다(최근 {max_days or '전체'}일)")
    _post_optimal_status(rid, "running", "계산 중...")
    threading.Thread(target=_optimizer_manual_body, args=(_sp_env(), rid, max_days), name="strategy-optimizer-manual", daemon=True).start()


def _optimizer_tick(kis) -> None:
    """메인 루프(2초)에서 호출. 자료가 늘었고 장이 끝났으면 백그라운드로 최적값을 다시 계산한다."""
    if _sp is None or not OPTIMIZER_ENABLED:
        return
    _optimizer_manual_check()        # ⭐ 2026-10-18: 대시보드 수동 요청(장중에도 처리)
    now_t = time.time()
    if now_t - _opt_state["last_check"] < OPTIMIZER_CHECK_SEC:
        return
    _opt_state["last_check"] = now_t
    kst = datetime.now(KST)
    if is_trading_day(kst.date()) and "08:30" <= kst.strftime("%H:%M") < _optimizer_after(kst.date()):
        return
    if _sp.is_running():
        return
    sig = _sp.data_signature(DAY_DIR)
    if sig == _sp.load_optimal().get("data_sig") or sig == _opt_state["last_sig_tried"]:
        return
    _opt_state["last_sig_tried"] = sig
    logger.info("[최적화] 새 이력 자료 감지 - 전략별 최적값을 백그라운드로 다시 계산합니다")
    th = threading.Thread(target=_optimizer_body, args=(_sp_env(),), name="strategy-optimizer", daemon=True)
    th.start()


_tick_err_ts = 0.0


def _effective_start_time(day: date) -> str:
    """대시보드 시작시각(get_intraday_start_time)에 개장 순연일 보정을 더한 오늘의 실제 시작시각.
    ⭐ 2026-10-18: 전략별 시작시각이 더 이르면 그 시각부터 체크 루프가 돈다(각 전략은 자기 시작시각 전엔 판단하지 않는다)."""
    base = _shift_hhmm(get_intraday_start_time(), _open_shift_sec(day.isoformat()))
    try:
        starts = (get_strategy_settings().get("strategy_start") or {})
        early = []
        for k, v in starts.items():
            if k in _INTRADAY_START_MODES and _valid_hhmm(v, k):
                early.append(_shift_hhmm(_valid_hhmm(v, k), _open_shift_sec(day.isoformat())))
        return min([base] + early)
    except Exception:
        return base


def _intraday_tick(kis) -> None:
    """20초 루프 사이에도 2초 단위로 매매간격 도달 여부를 확인해 체크 지연을 줄인다(간격 미도달이면 즉시 반환)."""
    global _tick_err_ts
    if time.time() - _tick_err_ts < 60:
        return
    try:
        now = datetime.now(KST)
        if not is_trading_day(now.date()):
            return
        # ⭐ 패치: "HH:MM" <= "15:20" 은 15:20:59 까지 통과했다 -> 초 단위 컷오프(15:20:00)로 교체
        if _effective_start_time(now.date()) <= now.strftime("%H:%M") and not _past_new_order_cutoff(now):
            intraday_trend_check_and_trade(kis)
    except Exception as e:
        _tick_err_ts = time.time()
        logger.error(f"[투자주체매매동향] 체크/매매 실패: {e}")
        notify_alert("error", f"투자주체 체크/매매 실패: {e}")


# ⭐ 2026-09-30 신규: 중복 실행 방지. 구버전/신버전 프로세스가 동시에 돌면서 같은 상태파일
# (intraday_trend_state.json 등)을 서로 덮어써 지수반등의 당일 저점이 리셋되고(진입 누락), 같은
# 신호로 주문이 중복될 위험이 있었다. 이미 실행 중이면 즉시 종료한다(OS 파일잠금이라 프로세스가
# 죽으면 자동 해제된다).
# ⭐ 2026-09-30 수정: 잠금 파일을 /sdcard(FUSE, flock 동작 불안정)가 아니라 홈 디렉터리에 두고,
# "이미 잠김(EAGAIN/EWOULDBLOCK)"일 때만 중복으로 판단한다. 그 외 오류(지원 안 됨 등)는 오탐으로
# 매매가 막히지 않도록 경고만 하고 계속 진행한다.
def _instance_lock_path() -> str:
    for base in (os.path.expanduser("~"), tempfile.gettempdir(), os.path.dirname(os.path.abspath(__file__))):
        try:
            if base and os.path.isdir(base) and os.access(base, os.W_OK):
                return os.path.join(base, "main_trading.lock")
        except Exception:
            continue
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "main_trading.lock")


INSTANCE_LOCK_FILE = _instance_lock_path()
_instance_lock_fh = None


def _acquire_instance_lock() -> None:
    global _instance_lock_fh
    try:
        import fcntl
        import errno as _errno
    except Exception:
        logger.warning("[중복실행방지] fcntl 사용 불가 - 잠금 없이 계속 진행")
        return
    try:
        fh = open(INSTANCE_LOCK_FILE, "a+")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (_errno.EAGAIN, _errno.EWOULDBLOCK):
                try:
                    fh.seek(0)
                    holder = fh.read().strip() or "?"
                except Exception:
                    holder = "?"
                logger.critical(f"[중복실행방지] 이미 다른 main_trading.py 프로세스가 실행 중(PID {holder}, "
                                f"errno={e.errno}, lock={INSTANCE_LOCK_FILE}) - 이 프로세스는 종료합니다")
                raise SystemExit(1)
            logger.warning(f"[중복실행방지] 잠금 미지원/오류(errno={e.errno}: {e}) - 잠금 없이 계속 진행")
            fh.close()
            return
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        _instance_lock_fh = fh   # 프로세스 종료까지 핸들 유지
    except SystemExit:
        raise
    except Exception as e:
        logger.warning(f"[중복실행방지] 잠금 처리 실패 (무시하고 계속): {e}")


# ═══════════════════════════════════════════════════════════════════════════
# ⭐ v5.30 신규: 수집/하우스키핑 스레드와 감시
#   매매 스레드(메인) = 주문·청산·전략 판단만. 아래 스레드는 매매 상태(원장/주문)를 바꾸지 않는다.
# ═══════════════════════════════════════════════════════════════════════════
_bg = {"threads": {}, "specs": {}, "beat": {}, "warned": {}}


def _bg_beat(name: str) -> None:
    _bg["beat"][name] = time.time()


def _bg_set_low_priority() -> None:
    """⭐ v5.31: 이 스레드의 KIS 호출을 저우선으로 표시(kis_client v2.4 유량 게이트에서 매매 스레드/주문이 항상 먼저). 구버전 클라이언트면 무시."""
    try:
        _kcv2.set_thread_priority("low")
    except Exception:
        pass


def _kis_token_keepalive(kis) -> None:
    """⭐ v5.31: 토큰을 만료 전에 백그라운드에서 미리 갱신(주문 스레드가 갱신 재시도에 묶이지 않게). 구버전 클라이언트면 무시."""
    fn = getattr(kis, "_ensure_token_valid", None)
    if callable(fn):
        fn()


def _fast_collector_loop(kis) -> None:
    """1분 표본 전용. (COLLECTOR_SLOW_SEPARATE_THREAD=False 면 5분 표본/분봉 누적/마감 후 분봉도 여기서 순차 실행)"""
    _bg_set_low_priority()
    name = "collector-fast"
    steps = [_similarity_sample_and_record]
    if not COLLECTOR_SLOW_SEPARATE_THREAD:
        steps += [_slow_sample_and_record, _accumulate_index_bars, _collect_minute_bars_after_close]
    while True:
        t0 = time.time()
        for _step in steps:
            try:
                _step(kis)
            except Exception as e:
                logger.error(f"[수집스레드] {getattr(_step, '__name__', _step)} 예외(무시하고 계속): {e}")
            _bg_beat(name)
        time.sleep(max(0.05, COLLECTOR_TICK_SEC - (time.time() - t0)))


def _slow_collector_loop(kis) -> None:
    """5분 표본 / 지수·선물 분봉 장중 누적 / 장 마감 후 분봉 수집. 1분 표본과 독립(여기가 길어져도 1분 표본은 안 늦는다)."""
    _bg_set_low_priority()
    name = "collector-slow"
    steps = (_slow_sample_and_record, _accumulate_index_bars, _collect_minute_bars_after_close)
    while True:
        t0 = time.time()
        for _step in steps:
            try:
                _step(kis)
            except Exception as e:
                logger.error(f"[수집스레드] {getattr(_step, '__name__', _step)} 예외(무시하고 계속): {e}")
            _bg_beat(name)
        time.sleep(max(0.05, COLLECTOR_SLOW_TICK_SEC - (time.time() - t0)))


def _hk_new_state() -> dict:
    return {"last_hb": time.time(), "last_dash": 0.0, "last_log_hb": time.time()}


def _housekeeping_once(kis, st: dict) -> None:
    """하트비트/대시보드 갱신(종전 main() 안쪽 블록 그대로). 각 단계 예외는 격리."""
    now_str = datetime.now(KST).strftime("%H:%M")
    # 매매 로직이 몰리는 시간대는 대시보드 하트비트를 완전히 건너뛴다(주문/체결확인 API 와 경합 방지)
    skip_now = _in_dashboard_skip_window(now_str)
    # ⭐ API 호출 없이 로그만 갱신 - watchdog 오탐 방지용 (skip_now 여부와 무관하게 항상 실행)
    if time.time() - st["last_log_hb"] > HK_LOG_HEARTBEAT_INTERVAL_SEC:
        st["last_log_hb"] = time.time()      # 예외가 나도 2초마다 반복되지 않도록 먼저 갱신
        try:
            logger.info(f"⏱ 정상 대기 중 (모드: {_build_mode_desc()})")
        except Exception as _e:
            logger.warning(f"하트비트 모드 설명 생성 실패(무시): {_e}")
    if not skip_now and (time.time() - st["last_hb"] > HK_HEARTBEAT_INTERVAL_SEC):
        st["last_hb"] = time.time()
        st["last_dash"] = time.time()
        try:
            holding_inv = get_holding_qty(kis, INVERSE_SYMBOL)
            holding_k200 = get_holding_qty(kis, KOSPI200_SYMBOL)
            mode_desc = _build_mode_desc()
            logger.info(f"💓 (모드: {mode_desc} / 보유: 인버스 {holding_inv}주, KOSPI200 {holding_k200}주)")
            update_dashboard(kis, "정상 운영 중", mode_desc)
        except Exception as e:
            logger.warning(f"[하트비트] 잔고/대시보드 갱신 실패(무시하고 계속): {e}")
    elif not skip_now and (time.time() - st["last_dash"] > HK_DASHBOARD_UPDATE_INTERVAL_SEC):
        st["last_dash"] = time.time()
        try:
            update_dashboard(kis, "정상 운영 중", _build_mode_desc())
        except Exception as e:
            logger.warning(f"[대시보드] 주기 갱신 실패(무시하고 계속): {e}")


def _housekeeping_loop(kis, st: dict) -> None:
    _bg_set_low_priority()
    name = "housekeeping"
    while True:
        for _step in (_kis_token_keepalive, _ledger_reset_poll, handle_manual_investor_trend_request, _optimizer_tick, _rb_tick):
            try:
                _step(kis)
            except Exception as e:
                logger.error(f"[하우스키핑] {getattr(_step, '__name__', _step)} 예외(무시하고 계속): {e}")
        try:
            _housekeeping_once(kis, st)
        except Exception as e:
            logger.error(f"[하우스키핑] 하트비트/대시보드 예외(무시하고 계속): {e}")
        _bg_beat(name)
        time.sleep(2.0)


def _bg_spawn(name: str) -> None:
    target, args, stall = _bg["specs"][name]
    th = threading.Thread(target=target, args=args, name=name, daemon=True)
    _bg["threads"][name] = th
    _bg["beat"][name] = time.time()
    th.start()


def _bg_start_all(kis, hk_state: dict) -> None:
    if COLLECTOR_THREAD_ENABLED:
        _bg["specs"]["collector-fast"] = (_fast_collector_loop, (kis,), BG_STALL_WARN_SEC)
        if COLLECTOR_SLOW_SEPARATE_THREAD:
            _bg["specs"]["collector-slow"] = (_slow_collector_loop, (kis,), BG_STALL_WARN_SLOW_SEC)
    if HOUSEKEEPING_THREAD_ENABLED:
        _bg["specs"]["housekeeping"] = (_housekeeping_loop, (kis, hk_state), BG_STALL_WARN_SLOW_SEC)
    for name in _bg["specs"]:
        _bg_spawn(name)
    if JOURNAL_WRITER_ENABLED:
        _jw_ensure()
    _watchdog_ensure(kis)
    logger.info("🧵 백그라운드 스레드 시작: " + (", ".join(list(_bg["specs"]) + (["journal-writer", "snapshot-writer"] if JOURNAL_WRITER_ENABLED else []) + (["watchdog"] if WATCHDOG_THREAD_ENABLED else [])) or "없음(단일 스레드)"))


def _bg_alert_async(level: str, msg: str) -> None:
    # notify_alert 는 HTTP 호출이라 매매 스레드를 막지 않게 별도 스레드로 보낸다
    threading.Thread(target=notify_alert, args=(level, msg), daemon=True).start()


def _bg_supervise(kis) -> None:
    """죽은 스레드는 다시 띄우고, 장중에 응답이 없는(API 호출에 걸려 있는) 스레드는 경고한다."""
    try:
        if JOURNAL_WRITER_ENABLED:
            for _k, _nm in (("thread", "journal-writer"), ("thread2", "snapshot-writer")):
                th = _jw.get(_k)
                if th is not None and not th.is_alive():
                    logger.error(f"[스레드감시] {_nm} 가 종료돼 다시 띄웁니다")
                    _jw_ensure()
            _jw_check_stall()          # v5.31: 저장 스레드 정지 시 대기 줄을 스필로
        now_t = time.time()
        hms = datetime.now(KST).strftime("%H:%M")
        in_hours = is_trading_day(datetime.now(KST).date()) and "09:00" <= hms <= "15:35"
        for name, (target, args, stall) in list(_bg["specs"].items()):
            th = _bg["threads"].get(name)
            if th is None or not th.is_alive():
                logger.error(f"[스레드감시] {name} 스레드가 종료돼 다시 띄웁니다")
                _bg_alert_async("error", f"{name} 스레드가 종료돼 자동 재기동했습니다")
                _bg_spawn(name)
                try:
                    _pr = getattr(kis, "prune_sessions", None)      # kis_client v2.5: 죽은 스레드의 Session 닫기
                    if callable(_pr):
                        _pr()
                except Exception:
                    pass
                continue
            idle = now_t - _bg["beat"].get(name, now_t)
            if in_hours and idle > stall:
                if now_t - _bg["warned"].get(name, 0.0) > 300:
                    _bg["warned"][name] = now_t
                    logger.warning(f"[스레드감시] {name} 가 {int(idle)}초째 응답이 없습니다(KIS 호출 지연/장애 의심) - 매매 스레드는 영향 없음")
                    _bg_alert_async("warning", f"{name} 스레드 {int(idle)}초째 응답 없음(표본 수집 지연 의심)")
    except Exception as e:
        logger.debug(f"[스레드감시] 점검 예외(무시): {e}")


def _watchdog_loop(kis) -> None:
    """v5.32: 스레드 감시 + 저장 정지 스필 전용 스레드. KIS/HTTP 호출 없이 로컬 검사만 하므로 매매 스레드가 체결 대기에 묶여도 계속 돈다."""
    while True:
        try:
            _bg_supervise(kis)
        except Exception as e:
            logger.debug(f"[watchdog] 점검 예외(무시): {e}")
        time.sleep(max(1.0, WATCHDOG_TICK_SEC))


def _watchdog_ensure(kis) -> None:
    """watchdog 스레드가 없거나 죽었으면 띄운다(매 틱 호출해도 로컬 검사뿐). WATCHDOG_THREAD_ENABLED=False 면 아무것도 안 한다."""
    if not WATCHDOG_THREAD_ENABLED:
        return
    th = _bg.get("watchdog")
    if th is None or not th.is_alive():
        if th is not None:
            logger.error("[스레드감시] watchdog 스레드가 종료돼 다시 띄웁니다")
        th = threading.Thread(target=_watchdog_loop, args=(kis,), name="watchdog", daemon=True)
        _bg["watchdog"] = th
        th.start()


def _install_term_handler() -> None:
    """v5.32: SIGTERM(워치독 kill 등) 때 대기 중인 표본 저장을 비우고 종료한다(atexit 는 시그널 종료에선 실행되지 않는다)."""
    try:
        import signal

        def _h(signum, frame):
            try:
                logger.warning("SIGTERM 수신 - 대기 중인 표본 저장을 비우고 종료합니다")
                _jw_flush(3.0)
            except Exception:
                pass
            sys.exit(143)
        signal.signal(signal.SIGTERM, _h)
    except Exception as e:      # 메인 스레드가 아니거나 지원하지 않는 환경
        logger.debug(f"[종료처리] SIGTERM 핸들러 설치 생략: {e}")


def _liq_next_delay(today: date) -> float:
    """청산 함수 다음 호출까지 대기: 완료 전이면 FINAL_LIQ_RETRY_SEC, 완료 후엔 종전 주기(가상청산/요약 갱신)."""
    try:
        if _load_intraday_state().get("final_sell_done_date") == today.isoformat():
            return FINAL_LIQ_DONE_POLL_SEC
    except Exception:
        pass
    return FINAL_LIQ_RETRY_SEC


# ⭐ 2026-11-16 신규: 실주문 우선 정렬. 매매 단계는 순서대로 실행되므로, 가상 전략이 앞에 있으면 그 처리 시간만큼 실주문이 밀린다.
#   전략 단계만 "실주문 켜짐 → 가상" 순으로 정렬하고, 각 그룹 안에서는 대시보드 번호(priority) 순(번호 없으면 원래 순서). 익절/위험관리/수동요청(앞)과
#   표본 수집/하우스키핑(뒤)은 그대로 둔다. 설정은 매 틱 다시 읽으므로(캐시) 대시보드에서 매매 적용을 바꾸면 다음 틱부터 반영된다.
_STEP_LIVE_FLAG = {"_b8b_tick_guarded": "b8b_enabled", "_a10b_tick_guarded": "a10b_enabled", "_s4_tick_guarded": "s4_enabled",
                   "_a7a_tick_guarded": "a7a_enabled", "_a8_tick_guarded": "a8_enabled", "_s15_tick_guarded": "s15_enabled", "_am_tick_guarded": "amom_enabled", "_s15m_tick_guarded": "s15_enabled"}
_INTRADAY_LIVE_MODES = (STRATEGY_MODE_INDIVIDUAL, STRATEGY_MODE_CONSENSUS, STRATEGY_MODE_PAIR, STRATEGY_MODE_SIMILARITY,
                        STRATEGY_MODE_IDX_MOMENTUM, STRATEGY_MODE_S5U)      # _intraday_tick 이 실주문으로 처리하는 방식들


def _step_is_live(step, cfg: dict, modes: set) -> bool:
    """이 전략 단계가 지금 실주문 상태인지. 판단이 애매하면 True(=앞쪽 유지, 종전 위치와 같은 쪽)."""
    if step is _intraday_tick:
        return any(m in modes for m in _INTRADAY_LIVE_MODES)
    flag = getattr(step, "live_flag", None) or _STEP_LIVE_FLAG.get(getattr(step, "__name__", ""))
    if flag is None:
        return True
    return bool(cfg.get(flag))


def _step_priority(step, cfg: dict, modes: set) -> int:
    """이 단계의 대시보드 번호(작을수록 먼저). 번호 없으면 맨 뒤(같은 번호/없음끼리는 원래 순서). _intraday_tick 은 켜진 방식들 중 가장 작은 번호."""
    prio = cfg.get("priority") or {}
    if step is _intraday_tick:
        nums = [prio[m] for m in _INTRADAY_LIVE_MODES if m in modes and isinstance(prio.get(m), int)]
        return min(nums) if nums else PRIORITY_MAX + 1
    flag = getattr(step, "live_flag", None) or _STEP_LIVE_FLAG.get(getattr(step, "__name__", ""))
    _fk = flag[:-len("_enabled")] if flag else None
    v = prio.get(_fk) if _fk else None
    if isinstance(v, int):
        return v
    return FRONT_DEFAULT_PRIORITY.get(_fk, PRIORITY_MAX + 1)


def _order_strategy_steps(steps: list, state: dict) -> list:
    """실주문 켜진 전략 단계를 앞으로, 각 그룹 안에서는 대시보드 번호 순(번호 없으면 원래 순서). 실패하면 원래 순서 그대로."""
    try:
        cfg = get_strategy_settings()
        modes = set(cfg.get("modes") or [])
        idx = {id(st): i for i, st in enumerate(steps)}
        _key = lambda st: (_step_priority(st, cfg, modes), idx[id(st)])
        live = sorted([st for st in steps if _step_is_live(st, cfg, modes)], key=_key)
        rest = sorted([st for st in steps if not _step_is_live(st, cfg, modes)], key=_key)
        sig = tuple((getattr(st, "__name__", str(st)), _step_priority(st, cfg, modes)) for st in live)
        if sig != state.get("sig"):
            state["sig"] = sig
            _txt = ", ".join(f"{n.strip('_').replace('_tick_guarded', '').replace('_tick', '')}" + (f"#{p}" if p <= PRIORITY_MAX else "") for n, p in sig) or "-"
            logger.info(f"[루프순서] 실주문 전략 {len(live)}개를 앞으로(번호 순): {_txt} (가상 {len(rest)}개는 뒤)")
        return live + rest
    except Exception as e:
        if not state.get("err_logged"):
            state["err_logged"] = True
            logger.warning(f"[루프순서] 실주문 우선 정렬 실패 - 원래 순서로 실행(무시): {e}")
        return list(steps)


def main():
    _acquire_instance_lock()
    _install_term_handler()
    real_or_virtual = "모의투자" if USE_VIRTUAL else "⚠️ 실전투자(실거래)"
    mode_desc = _build_mode_desc()
    logger.info(f"=== 교체매매 시스템 시작 ({real_or_virtual} / {mode_desc} / DRY_RUN={DRY_RUN}) ===")

    _acquire_wake_lock()
    _ambig_load_once()      # 재시작 전 접수 불명 매수를 바로 복원(청산 완료 판정·보유한도에 반영)
    if not USE_VIRTUAL and not DRY_RUN and MAX_TOTAL_POSITION_KRW <= 0:
        logger.warning("⚠️ 실전 매매인데 MAX_TOTAL_POSITION_KRW=0 - 전 전략 합계 보유금액 상한이 적용되지 않습니다"
                       "(매수는 주문가능수량으로만 제한됨). 자본에 맞는 상한(원)을 설정하세요.")

    # ── KIS 클라이언트 초기화 재시도 ──────────────────────────────
    # build_kis_client() 안의 토큰 발급이 실패하면(순간적 연결거부/서버 점검 등)
    # 예전에는 여기서 예외가 그대로 위로 전파되어 프로그램 전체가 종료됐다.
    # (아래 main() 밖의 try/except가 잡긴 하지만, 그 뒤로는 재실행이 수동이거나
    #  Pydroid 루프 재시작에 의존해야 했음) 몇 분 간격으로 몇 차례 더 시도해서
    # 짧은 순단/점검 창 정도는 넘기고 넘어가도록 한다.
    KIS_INIT_MAX_RETRIES = 6
    KIS_INIT_RETRY_WAIT_SEC = 60
    kis = None
    for attempt in range(1, KIS_INIT_MAX_RETRIES + 1):
        try:
            kis = build_kis_client(use_virtual=USE_VIRTUAL)
            logger.info(f"✅ KIS 클라이언트 초기화 성공 (시도 {attempt}회)")
            break
        except Exception as e:
            if attempt < KIS_INIT_MAX_RETRIES:
                logger.error(
                    f"KIS 클라이언트 초기화 실패({attempt}/{KIS_INIT_MAX_RETRIES}) "
                    f"- {KIS_INIT_RETRY_WAIT_SEC}초 후 재시도\n"
                    f"  • 증상: {str(e)[:100]}\n"
                    f"  • 서버: {'openapi.koreainvestment.com:9443(실전)' if not USE_VIRTUAL else 'openapivts.koreainvestment.com:29443(모의)'}\n"
                    f"  • 원인 추정: 한국투자증권 서버 일시 장애/점검 또는 네트워크 순단"
                )
                time.sleep(KIS_INIT_RETRY_WAIT_SEC)
            else:
                logger.critical(
                    f"⚠️ KIS 클라이언트 초기화 {KIS_INIT_MAX_RETRIES}회 모두 실패 - 프로그램 종료\n"
                    f"  • 최종 증상: {str(e)[:150]}\n"
                    f"  • 원인 추정:\n"
                    f"    1) 한국투자증권 서버 장애/점검 중\n"
                    f"    2) 통신사 네트워크 차단 (특히 모바일 데이터망)\n"
                    f"    3) appkey/secret 자체가 잘못됨\n"
                    f"  • 해결 방법:\n"
                    f"    - 잠시 후 재실행해보기\n"
                    f"    - 한국투자증권 개발자센터(KIS Developers)에서 appkey/secret 재확인\n"
                    f"    - 한국투자증권 고객센터에 문의\n"
                    f"    - 모의투자(USE_VIRTUAL=True)로 테스트하면 실전과 별개 서버 상태 확인 가능"
                )
                raise

    if kis is None:
        raise RuntimeError("KIS 클라이언트 초기화 실패 - kis 객체가 None")

    _ensure_last_prices(kis)
    _push_strategy_summary()
    _push_tuning_registry(force=True)      # 대시보드 설정 입력 화면용 항목 목록(실패해도 무시)
    if _sp is not None:
        _sp.configure(log=logger)
        _push_strategy_optimal()
    # ⭐ v5.30: 표본 수집/저장/대시보드를 매매 루프(이 스레드)에서 분리한다.
    #   수집 스레드가 있으면 청산 등 wait_for_fill 중에도 수집이 멈추지 않으므로 유휴 훅(IDLE_HOOK)은 쓰지 않는다.
    #   (v5.29 이전: 2026-10-14 청산 대기 중에도 1분 표본을 이어가려고 이 훅으로 표본을 수집했다 - 수집 스레드를 끄면 그대로 복원)
    if COLLECTOR_THREAD_ENABLED:
        _kcv2.IDLE_HOOK = None
    else:
        _kcv2.IDLE_HOOK = lambda: _similarity_sample_and_record(kis)
    hk_state = _hk_new_state()
    _bg_start_all(kis, hk_state)

    # ⭐ 수정 #15(심각도 낮음): 아래에서 매일 날짜가 바뀔 때마다 다시 확인하므로
    # 여기서는 "마지막으로 확인한 날짜"의 초기값만 잡아둔다(중복 확인 방지용).
    last_year_coverage_check_date = datetime.now(KST).date()
    _check_holiday_list_year_coverage(last_year_coverage_check_date)

    # 매 틱 실행하는 매매 단계(각 단계 예외는 개별 격리). 단계 안에서 자체 간격/시각 판단으로 대부분 즉시 반환한다.
    _steps_head = [_take_profit_tick_guarded,                                                         # ⭐ 2026-11-05: 익절(다른 전략 평가보다 먼저)
                   _risk_guard_tick_guarded]                                                          # ⭐ 2026-11-11: 위험관리(한도/합산한도 청산·중지)
    _steps_strategy = [_s15_tick_guarded, _s15m_tick_guarded, _am_tick_guarded, _intraday_tick, _b8b_tick_guarded, _a10b_tick_guarded,
                       _s4_tick_guarded, _s4p_tick_guarded, _s6_tick_guarded,                       # S 리더추종
                       _a2_tick_guarded, _a4_tick_guarded, _a7a_tick_guarded, _a7b_tick_guarded,    # 주체 단독 추종
                       _a8_tick_guarded, _a8n_tick_guarded, _a8p_tick_guarded,                      # A8 합성
                       _vh9_tick_guarded, _vh11_tick_guarded] + list(_XF_TICK_FNS) + [_xadd_tick_guarded]   # V 괴리 역추세 + X 확인 필터 변형 + 추가전략(옵션 OFF 면 즉시 반환)
    _steps_tail = []
    if not COLLECTOR_THREAD_ENABLED:      # 수집 스레드를 끈 경우: v5.29 처럼 매매 루프에서 순차 실행
        _steps_tail += [_similarity_sample_and_record, _slow_sample_and_record, _accumulate_index_bars,
                        _collect_minute_bars_after_close]
    if not HOUSEKEEPING_THREAD_ENABLED:
        _steps_head = [handle_manual_investor_trend_request] + _steps_head
        _steps_tail += [_optimizer_tick, _rb_tick]
    _order_state = {}

    def _iter_trade_steps():
        """앞 단계(익절/위험관리) 실행 뒤에 정렬한다 - 정렬용 설정 조회가 익절을 지연시키지 않게."""
        yield from _steps_head
        yield from _order_strategy_steps(_steps_strategy, _order_state)      # ⭐ 2026-11-16: 실주문 전략 우선
        yield from _steps_tail

    liq_next_ts = 0.0
    giveup_next_ts = 0.0
    reset_next_ts = 0.0
    sup_next_ts = time.time() + BG_SUPERVISE_SEC

    while True:
        tick_t0 = time.time()
        try:
            now = datetime.now(KST)
            today = now.date()
            now_str = now.strftime("%H:%M")

            # ⭐ 수정 #15: 연도 경계 공휴일 목록 확인(날짜가 바뀔 때마다 1회, 로컬 검사)
            if today != last_year_coverage_check_date:
                _check_holiday_list_year_coverage(today)
                last_year_coverage_check_date = today

            # (1) 청산 최우선 - 15:25:00 직후 바로 시작(종전: 20초 바깥 루프 + 표본 수집 시간만큼 지연)
            if is_trading_day(today):
                if INTRADAY_FINAL_SELL_TIME <= now_str <= INTRADAY_LIQ_RETRY_END_TIME:
                    if tick_t0 >= liq_next_ts:
                        try:
                            intraday_final_liquidation(kis)
                        except Exception as e:
                            logger.error(f"[개인매매동향] 종가전 전량청산 실패: {e}")
                            notify_alert("error", f"종가전 전량청산 실패: {e}")
                        liq_next_ts = time.time() + _liq_next_delay(today)
                elif now_str > INTRADAY_LIQ_RETRY_END_TIME:
                    if tick_t0 >= giveup_next_ts:
                        try:
                            _liquidation_giveup_check(today)
                        except Exception as e:      # ⭐ v5.27: 점검 예외가 루프를 통째로 건너뛰게 하지 않는다
                            logger.warning(f"[투자주체매매동향] 청산 미완료 점검 예외(무시하고 계속): {e}")
                        giveup_next_ts = time.time() + 20.0

            # (2) 전략 판단/주문 - 각 단계를 개별 보호: 한 단계의 예외가 나머지 단계(특히 매매/청산)와 프로세스 전체를 멈추지 않게 한다.
            _steps_t0 = time.time()
            _slow_steps = []
            for _step in _iter_trade_steps():
                _st0 = time.time()
                try:
                    _step(kis)
                except Exception as e:
                    logger.error(f"[루프단계] {getattr(_step, '__name__', _step)} 예외(무시하고 계속): {e}")
                _st_dt = time.time() - _st0
                if _st_dt >= STEP_SLOW_WARN_SEC:
                    _slow_steps.append((getattr(_step, '__name__', str(_step)), _st_dt))
            _steps_dt = time.time() - _steps_t0
            if _steps_dt >= STEP_TOTAL_WARN_SEC or _slow_steps:
                _top = ", ".join(f"{n} {d:.0f}초" for n, d in sorted(_slow_steps, key=lambda x: -x[1])[:5]) or "-"
                logger.warning(f"[주문지연] 이번 틱 매매 단계 합계 {_steps_dt:.0f}초 (느린 단계: {_top}) - 같은 시각 다른 전략의 평가/주문이 그만큼 밀림")
                if _steps_dt >= STEP_TOTAL_ALERT_SEC:
                    notify_alert("warning", "매매 단계가 90초 이상 걸려 일부 전략 평가가 밀리거나 건너뛰어질 수 있음(로그 [주문지연] 확인)")

            # (3) 대시보드 원장 리셋 요청 - 원장을 바꾸므로 매매 스레드에서 처리(폴링만 간격 제한)
            if tick_t0 >= reset_next_ts:
                reset_next_ts = tick_t0 + LEDGER_RESET_POLL_SEC
                try:
                    handle_manual_ledger_reset_request(kis)
                except Exception as e:
                    logger.error(f"[루프단계] handle_manual_ledger_reset_request 예외(무시하고 계속): {e}")

            # (4) 하우스키핑 스레드를 끈 경우: 종전처럼 이 루프에서 하트비트/대시보드
            if not HOUSEKEEPING_THREAD_ENABLED:
                try:
                    _housekeeping_once(kis, hk_state)
                except Exception as e:
                    logger.error(f"[하우스키핑] 하트비트/대시보드 예외(무시하고 계속): {e}")

            # (5) 스레드 감시(10초마다, 로컬 검사)
            if WATCHDOG_THREAD_ENABLED:
                _watchdog_ensure(kis)          # v5.32: 감시 자체는 전용 스레드가 하고, 여기선 그 스레드가 살아 있는지만 본다
            elif tick_t0 >= sup_next_ts:
                sup_next_ts = tick_t0 + BG_SUPERVISE_SEC
                _bg_supervise(kis)

        except Exception as e:
            err_detail = traceback.format_exc()
            logger.error(f"메인 루프 에러: {e}\n{err_detail}")
            time.sleep(2)       # ⭐ v5.30: 각 단계가 개별 보호되므로 여기는 예외 상황뿐 - 종전 30초 대기(청산 구간 5초)는 매매를 오래 막아 짧게 줄임
            continue

        # 벽시계 기준 1초 주기(처리 시간이 길었으면 바로 다음 틱, 몰아서 따라잡지는 않음)
        time.sleep(max(0.05, MAIN_TICK_SEC - (time.time() - tick_t0)))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--rb-refresh", "--rb-check", "--rb-day"):      # ⭐ 2026-11-03: 리포트 기준 통계 수동 갱신/대조(매매 루프는 시작하지 않는다)
        sys.exit(_rb_cli(sys.argv[1:]))
    try:
        main()
    except KeyboardInterrupt:
        logger.info("사용자에 의해 중단됨")
    except Exception as e:
        logger.critical(f"치명적 에러로 프로그램 종료: {e}\n{traceback.format_exc()}")
        raise
