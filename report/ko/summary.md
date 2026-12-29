# 공개 LeRobot 데이터셋 정합성 실측 1차

2026-12-29 · 감사기 `lerobot-audit` v0.1 · 허깅페이스 공개 데이터셋 200개 감사, 197개 측정 완료(실패 3) · 같은 날 DROID 정답 대조 반영

## 결론

1. **실제로 찍힌 시각을 담은 데이터셋은 0개다.** 197개 중 196개(99.5%)는 `timestamp`가 `frame_index / fps`로 계산한 값이었다(차이 0.5 ms 미만). 남은 1개(periphanes/droid_filter_lerobot)도 같은 계산 격자에서 프레임을 잘라 낸 것이었다. 영상 364대의 프레임 시각(pts)도 모두 똑같은 간격이었다. 녹화 중 생긴 지터나 빠진 프레임은 데이터에 남지 않으므로 정합성은 신호 내용으로 거꾸로 재는 수밖에 없다.
2. **영상이 로봇 상태보다 늦다.** 어긋남을 판정한 카메라 260대 중 82%에서 영상이 상태보다 늦었다. 중앙값은 43 ms(1.1프레임)였다. 가장 많은 SO-100/101(카메라 95대)은 중앙 1.47프레임(약 49 ms) 늦었고 94%가 같은 방향이었다. 하드웨어 시각이 남아 있는 DROID 원본 49개 에피소드로 맞춰 보니 실제 어긋남은 16 ms 이상(DROID 추정 57 ms)이었고, 감사기는 고정 카메라 32 ms·손목 카메라 −2 ms로 작게 읽었다(`report/ground_truth.md`). 방향은 맞고 크기는 부풀리지 않았다. 다만 절대값에는 고정 카메라 ±30 ms 정도의 계통 오차가 있고(30 fps에서 ±1프레임), 손목 카메라는 20~60 ms 작게 읽을 수 있다. 그래서 "1프레임 넘게 59%, 2프레임 넘게 27%"는 추정치로만 읽는다. 1차 판에 있던 "한 데이터셋 안 카메라 두 대가 중앙 24 ms 다르다"는 뺐다. DROID에서 실제 시각 차이가 3 ms 이하인 카메라끼리도 감사기는 34 ms 차이를 냈기 때문이다.
3. **observation.state가 측정값이 아닌 데이터셋이 42개(21%)다.** 이 데이터셋들의 state는 action을 그대로, 또는 1~2프레임 밀어서 옮긴 값이었다(관절 절반 이상, 또는 정수 프레임 지연에 에피소드 사이 폭이 거의 없음). 42개 중 33개는 RoboCOIN 한 곳에서 나왔고(RoboCOIN 42개 중 79%), 나머지 9개는 여러 곳에 흩어져 있었다. 이런 데이터로 학습한 정책은 로봇이 실제로 어디에 있는지 보지 못한다.
4. **명령→상태 지연은 중앙 107 ms다.** 판정한 101개의 사분위는 94~151 ms였다. SO-100/101 53개는 중앙 3.2프레임(107 ms, 사분위 101~120 ms), ALOHA는 80 ms, YAM은 77 ms였다. 이 값은 통신 지연만이 아니다. DROID 원본 시각으로 보면 226 ms 중 한 프레임(67 ms)은 '상태를 읽고 한 프레임 뒤에 명령을 보내는' 기록 순서 몫이고 나머지 약 160 ms가 서보가 따라가는 시간이었다. 197개 중 49%는 판정하지 못했다. 복사본(42), 에피소드 1~2개뿐(25), action이 변화량(10) 순으로 많았다. 이름은 같은 `action`이어도 데이터셋마다 뜻(리더 암 관절값, 좌표 목표, 변화량)이 다르다. 같은 DROID 원본도 변환판에 따라 관절 목표면 약 225 ms(상관 0.9), 좌표 목표면 약 500 ms(상관 0.4)로 갈렸다.
5. **단위·좌표계·보정 표기는 드물다.** 단위를 적은 곳은 25%였지만 RoboCOIN을 빼면 155개 중 7개(5%)뿐이다. 좌표계는 23%(RoboCOIN을 빼면 2%), 보정 파일이나 보정 언급은 3%였다. README의 69%는 LeRobot 기본 틀을 그대로 두었다.
6. **기타 이상 신호.** 197개 중 63%에서 이상 신호가 적어도 하나 잡혔다. 많은 순으로 보면 로봇이 움직이는 동안 완전히 같은 영상 프레임이 2% 넘게 나온 곳이 31%였다. 명령은 움직이는데 상태 값이 0.3초 넘게 그대로인 곳이 7%, 한 프레임만 튀었다 돌아오는 상태 값이 10%였다. 검은 프레임은 3%, 쿼터니언 부호 뒤집힘은 1%였다.

**검증.** (1) 정답 대조: DROID 원본 52개 에피소드(13개 랩)의 하드웨어 시각과 맞췄다. 결과는 결론 2와 `report/ground_truth.md`. 같은 에피소드를 LeRobot 변환판(cadene/droid_1.0.1)에서 52개 모두 찾았고, 관절값·행·영상 프레임 짝이 원본과 같았다(변환이 어긋남을 더하지 않음). (2) 인위 지연: 데이터셋 4개(SO-101, SO-100, ALOHA 50 fps, Agilex)에 ±0.5~5프레임의 인위 지연을 넣었다. 추정기는 이 지연을 데이터셋 중앙값 기준 최대 오차 0.25프레임(5 ms), 대부분 0.1프레임 안으로 되찾았다. 에피소드 하나씩 보면 평균 절대 오차는 0.007~0.09프레임이었다. 상관이 0.3~0.5로 낮은 카메라 하나(Agilex 머리 카메라)만 에피소드 몇 개가 수 프레임씩 튀어 평균 0.70프레임이었다. Agilex는 state가 action 복사본이라 명령→상태 검증에서는 뺐다.

## 읽는 법

- 지연과 어긋남 숫자는 데이터셋(또는 카메라)마다 에피소드별 추정의 중앙값을 낸 뒤, 그 중앙값들을 다시 모은 분포다.
- 명령→상태 지연은 "Δaction과 Δstate의 상관이 가장 큰 시차"다. 통신 지연에 서보가 따라가는 시간까지 더해진 값이다.
- 영상→상태 어긋남이 양수면 영상이 늦다는 뜻이다. "영상 프레임 차이의 크기"가 "관절 속도 크기"를 몇 ms 늦게 따라오는지로 쟀다.
- 상관이 0.3보다 낮거나 봉우리가 탐색 범위 끝에 걸리거나 에피소드가 3개 미만이면 숫자를 내지 않고 '판정 못 함'으로 두었다.
- 데이터셋별 숫자는 `report/summary.csv`(한 줄에 하나), 원자료는 `results/<owner>__<name>.json`에 있다.

## 무엇을 쟀나

- 모집단: 허깅페이스 `LeRobot` 태그 데이터셋 91,036개(2026-12-29 01:5x 기준 목록).
- 고르기: gated 아님, 이름·태그·robot_type 으로 시뮬레이션·사람 1인칭 영상 제외, `meta/info.json` 에 action·observation.state·영상이 모두 있고 v2.x/v3.0 형식.
  - 받은 수 상위 100개: 받은 수 1위부터 213위까지 훑어 조건 맞는 100개.
  - 무작위 100개: 나머지 84,363개(이름·태그 거른 뒤)에서 시드 20261229로 섞어 118개를 열어 보고 조건 맞는 100개.
  - 감사 뒤 README·robot_type 으로 시뮬레이션임이 드러난 5개(`lists/excluded_sim.json`: OmniGibson·BEHAVIOR-1K 사본·Isaac Lab 등)를 빼고, 같은 규칙·같은 시드 순서의 다음 후보로 채웠다(상위는 216위까지 봄).
  - 목록: `lists/targets.jsonl`, 거른 기록 `lists/screen.jsonl`.
- 결과: 감사 200개 중 끝까지 잰 것 197개(상위 99, 무작위 98), 실패 3개.
  - 실패 이유(그 자체가 데이터 결함): 영상 디코드 오류(깨진 패킷) ×1; v3.0 인데 meta/episodes 파일이 없음 ×1; info.json 이 가리키는 데이터 parquet 가 없음(404, lance 형식 저장소) ×1
- 형식: v3.0 102, v2.1 80, v2.0 15. fps: 30.0→153, 15.0→12, 10.0→11, 50.0→7, 5.0→6, 20.0→3, 25.0→3, 3.75→1.
- 로봇 계열: SO-100/101 75, 기타 21, AI2 Alphabot 15, Franka 14, ALOHA 12, Unitree 9, Leju Kuavo 7, 모름 6, YAM 5, LeKiwi 4, WidowX 4, Unitree(이름 추정) 3, OpenArm 3, AgiBot 2, Google Robot 2, xArm 2, Agilex Cobot Magic(ALOHA형) 2, UR(이름 추정) 2, UR 1, Stretch 1, KUKA 1, Sawyer 1, Agilex Cobot Magic(ALOHA형)(이름 추정) 1, Airbot 1, ALOHA(이름 추정) 1, xArm(이름 추정) 1, Koch 1.
- 표본: v3.0은 첫 데이터 파일의 앞 에피소드 최대 50개, v2.x는 전체에서 고르게 24개. 카메라는 2대까지(고정 1 + 손목 1 우선), 카메라당 영상 500 MB·15,000프레임까지.

## 1. timestamp 가 실제로 찍힌 시각인가

- timestamp 열이 있는 197개 중 **196/197 (99%)가 `frame_index / fps` 계산값**(차이 0.5 ms 미만)이다.
- 분류: 계산값 196, 계산값(격자 위, 빠진 프레임·시작 어긋남) 1.
- 계산값이 아닌 것:

| 데이터셋 | fps | 분류 | 격자 위 간격 비율 | dt 표준편차 ms | 1.5/fps 넘는 간격 |
|---|---|---|---|---|---|
| periphanes/droid_filter_lerobot | 15.0 | 계산값(격자 위, 빠진 프레임·시작 어긋남) | 1.0 | 27.013 | 3 |

- 영상 pts 간격: 잰 카메라 364대 중 364/364 (100%)가 간격이 일정(표준편차 0.1 ms 미만)했다. 영상도 인코딩 때 fps 로 시각을 붙인 것이라 실제 셔터 시각 정보가 없다.
- 에피소드 창 안 영상 프레임 수 ≠ 데이터 줄 수: 8/364 (2%) 카메라, timestamp 에 맞는 프레임(±0.5/fps)이 없는 줄이 있는 카메라: 2대.

## 2. 명령(action) → 상태(observation.state) 지연

- 판정한 데이터셋: 101/197 (51%). 값은 데이터셋마다 에피소드 중앙값을 낸 뒤, 그 중앙값들의 분포다.

| 묶음 | 데이터셋 수 | 중앙값 ms | 사분위 ms | 10~90% ms |
|---|---|---|---|---|
| 전체 | 101 | 107.4 | 94.4 ~ 150.6 | 80.2 ~ 256.5 |
| 상관 ≥ 0.5 (믿을 만함) | 83 | 104.9 | 92.6 ~ 120.1 | 80.2 ~ 165.2 |
| 상관 0.3~0.5 (약함) | 18 | 302.2 | 173.9 ~ 520.7 | 86.9 ~ 592.6 |
| action 이 joint | 86 | 105.6 | 93.0 ~ 123.3 | 80.3 ~ 221.5 |
| action 이 cartesian | 9 | 502.2 | 464.2 ~ 562.8 | 255.6 ~ 592.6 |
| action 이 mixed | 5 | 125.0 | 2.2 ~ 166.1 | 1.9 ~ 254.2 |

로봇 계열별:

| 계열 | 데이터셋 수 | 중앙값 ms | 사분위 ms | 10~90% ms |
|---|---|---|---|---|
| SO-100/101 | 53 | 106.9 | 100.9 ~ 120.3 | 91.4 ~ 145.0 |
| 기타 | 10 | 115.7 | 97.0 ~ 144.2 | 88.5 ~ 181.1 |
| Franka | 9 | 464.2 | 226.8 ~ 502.2 | 225.3 ~ 534.1 |
| Unitree | 6 | 110.6 | 84.3 ~ 198.7 | 79.8 ~ 222.0 |
| YAM | 5 | 76.9 | 56.3 ~ 101.3 | 45.1 ~ 110.2 |
| WidowX | 4 | 442.0 | 236.5 ~ 592.6 | 137.8 ~ 592.6 |
| ALOHA | 3 | 80.2 | 78.4 ~ 88.7 | 77.3 ~ 93.8 |
| Unitree(이름 추정) | 2 | 2.0 | 1.8 ~ 2.1 | 1.8 ~ 2.2 |
| OpenArm | 2 | 94.4 | 90.2 ~ 98.5 | 87.8 ~ 100.9 |
| 모름 | 2 | 436.3 | 343.4 ~ 529.2 | 287.6 ~ 585.0 |
| LeKiwi | 1 | 166.1 | 166.1 ~ 166.1 | 166.1 ~ 166.1 |
| Agilex Cobot Magic(ALOHA형)(이름 추정) | 1 | -30.7 | -30.7 ~ -30.7 | -30.7 ~ -30.7 |
| ALOHA(이름 추정) | 1 | 62.6 | 62.6 ~ 62.6 | 62.6 ~ 62.6 |
| Koch | 1 | 106.7 | 106.7 ~ 106.7 | 106.7 ~ 106.7 |
| UR(이름 추정) | 1 | 256.5 | 256.5 ~ 256.5 | 256.5 ~ 256.5 |

fps 별(프레임 단위):

| fps | 데이터셋 수 | 중앙값 프레임 | 사분위 | 10~90% |
|---|---|---|---|---|
| 5.0 | 4 | 2.21 | 1.4 ~ 2.96 | 1.31 ~ 2.96 |
| 10.0 | 3 | 2.56 | 2.11 ~ 3.6 | 1.84 ~ 4.23 |
| 15.0 | 9 | 7.48 | 3.4 ~ 7.9 | 3.38 ~ 8.62 |
| 20.0 | 2 | 4.68 | 4.6 ~ 4.77 | 4.55 ~ 4.82 |
| 25.0 | 1 | 2.34 | 2.34 ~ 2.34 | 2.34 ~ 2.34 |
| 30.0 | 77 | 3.15 | 2.77 ~ 3.54 | 2.38 ~ 4.29 |
| 50.0 | 5 | 4.01 | 3.83 ~ 4.86 | 3.41 ~ 11.33 |

- 판정 못 함 이유: state가 action 복사본(0~2프레임 밀림) 31, 에피소드 1~2개뿐(3개 미만) 25, 복사본 의심(정수 지연·상관≈1) 11, action 이 변화량(delta) 10, 상관 낮음 7, action·state 차원/이름 안 맞음 6, 에피소드 짧음 2, 움직임 없음 2, 탐색 범위 끝 1, action·state 공간 다름(관절 vs 좌표) 1.
- state 가 action 과 90% 넘게 똑같은 값(복사본): 8개 — ConnorJiang/qg_act_rm75_to_seal, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_place_towel_flat, RoboCOIN/Agilex_Cobot_Magic_storage_towel, RoboCOIN/Agilex_Cobot_Magic_sweep_coffee_beans, RoboCOIN/Airbot_MMK2_organize_plate, andnetdeboer/Move_The_Pepsi_Box_gripper_measured_lead6_inpainted, brandonyang/umi-live-dataset
- state 가 한 프레임 전 action 과 똑같은 값: 20개 — GT-111/agibotworld_alpha_v3_eef, RoboCOIN/AI2_Alphabot_2_arrange_teaset, RoboCOIN/AI2_Alphabot_2_clink_glasses, RoboCOIN/AI2_Alphabot_2_heat_test_tube, RoboCOIN/AI2_Alphabot_2_insert_hose_into_hole, RoboCOIN/AI2_Alphabot_2_insert_straw, RoboCOIN/AI2_Alphabot_2_insert_water_pipe, RoboCOIN/AI2_Alphabot_2_organize_cosmetics, RoboCOIN/AI2_Alphabot_2_package_fruit, RoboCOIN/AI2_Alphabot_2_pick_stirring_rod, RoboCOIN/AI2_Alphabot_2_place_pen, RoboCOIN/AI2_Alphabot_2_sort_garbage_bag_and_box
- 200 ms 넘는 것: lerobot/droid_100 622.2ms(모름), Qu3tzal/bridgev2 592.6ms(WidowX), jesbu1/bridge_v2_lerobot 592.6ms(WidowX), cadene/droid 562.8ms(Franka), saaduddinM/rbo_oxe_base_droid_lerobot 526.9ms(Franka), periphanes/droid_filter_lerobot 502.2ms(Franka), IPEC-COMMUNITY/droid_lerobot 498.7ms(Franka), IPEC-COMMUNITY/furniture_bench_dataset_lerobot 464.2ms(Franka), CarolinePascal/grabette-april-tag-0 313.0ms(기타), IPEC-COMMUNITY/bridge_orig_lerobot 291.3ms(WidowX)
- 0 ms 이하(상태가 명령보다 앞섬): RoboCOIN/Agilex_Cobot_Magic_pick_duck_0 -30.7ms

## 3. 영상 → 상태 어긋남

- 잰 카메라 364대 중 판정 260대, 건너뜀 0대().
- 양수 = 영상이 상태보다 늦다. 값은 카메라마다 에피소드 중앙값.

| 묶음 | 카메라 수 | 중앙값 ms | 사분위 ms | 10~90% ms |
|---|---|---|---|---|
| 전체 | 260 | 43.3 | 5.8 ~ 68.4 | -14.8 ~ 107.0 |
| 고정 카메라 | 157 | 45.6 | 18.2 ~ 74.5 | -2.6 ~ 108.8 |
| 손목 카메라 | 103 | 35.7 | 0.8 ~ 60.2 | -21.7 ~ 90.5 |
| 코덱 h264 | 71 | 51.2 | 20.2 ~ 69.2 | 1.5 ~ 110.0 |
| 코덱 libdav1d | 189 | 38.0 | 1.7 ~ 68.2 | -22.1 ~ 106.0 |

로봇 계열별:

| 계열 | 카메라 수 | 중앙값 ms | 사분위 ms | 10~90% ms |
|---|---|---|---|---|
| SO-100/101 | 95 | 51.2 | 35.2 ~ 68.6 | 7.8 ~ 105.5 |
| 기타 | 23 | 45.4 | 20.4 ~ 75.6 | -15.4 ~ 130.1 |
| AI2 Alphabot | 23 | -22.7 | -41.4 ~ -6.6 | -58.7 ~ 36.3 |
| Franka | 22 | 5.9 | 0.2 ~ 42.0 | -3.2 ~ 109.8 |
| ALOHA | 19 | 12.9 | 3.6 ~ 49.8 | 1.6 ~ 80.1 |
| Unitree | 13 | 71.9 | 51.8 ~ 99.7 | 45.2 ~ 135.6 |
| Leju Kuavo | 13 | 60.4 | 45.4 ~ 66.8 | 40.2 ~ 90.4 |
| YAM | 10 | 6.2 | -46.8 ~ 21.6 | -56.9 ~ 22.9 |
| WidowX | 7 | 52.6 | 37.0 ~ 69.0 | 20.6 ~ 81.7 |
| Agilex Cobot Magic(ALOHA형) | 4 | 13.2 | -2.4 ~ 27.5 | -5.6 ~ 28.5 |
| Unitree(이름 추정) | 4 | 65.8 | 0.1 ~ 132.6 | -0.4 ~ 135.3 |
| UR(이름 추정) | 4 | 69.0 | 46.3 ~ 90.9 | 41.9 ~ 93.8 |
| 모름 | 4 | 244.5 | 24.5 ~ 457.7 | 9.7 ~ 460.3 |
| OpenArm | 3 | 58.8 | 48.0 ~ 72.4 | 41.5 ~ 80.6 |
| LeKiwi | 2 | 4.5 | 3.4 ~ 5.6 | 2.7 ~ 6.3 |
| AgiBot | 2 | 10.7 | 4.8 ~ 16.6 | 1.3 ~ 20.1 |
| Google Robot | 2 | 55.6 | 27.5 ~ 83.6 | 10.7 ~ 100.4 |
| UR | 2 | 89.1 | 88.0 ~ 90.1 | 87.3 ~ 90.8 |
| Agilex Cobot Magic(ALOHA형)(이름 추정) | 2 | 4.0 | 2.6 ~ 5.3 | 1.8 ~ 6.2 |
| ALOHA(이름 추정) | 2 | 8.2 | -41.6 ~ 58.1 | -71.6 ~ 88.1 |
| Koch | 2 | 41.2 | 27.2 ~ 55.2 | 18.8 ~ 63.6 |
| Stretch | 1 | -7.1 | -7.1 ~ -7.1 | -7.1 ~ -7.1 |
| Airbot | 1 | 272.0 | 272.0 ~ 272.0 | 272.0 ~ 272.0 |

- |어긋남| > 0.5프레임: 190/260 (73%), > 1프레임: 153/260 (59%), > 2프레임: 70/260 (27%). > 50 ms: 118/260 (45%), > 100 ms: 33/260 (13%).
- 판정 비율: 고정 카메라 157/235 (67%), 손목 카메라 103/129 (80%).
- 판정 못 함 이유: 에피소드 1~2개뿐(3개 미만) 50, 상관 낮음 45, 에피소드 짧음/영상 프레임 부족 4, 탐색 범위 끝 3, 영상 변화 없음 1, 움직임 없음 1.
- 한 데이터셋 안 두 카메라의 어긋남 차이: 중앙 23.6 ms, 90% 64.5 ms, 최대 345.9 ms (n=113).

어긋남이 큰 카메라:

| 데이터셋 | 카메라 | ms | 프레임 | 상관 | 종류 |
|---|---|---|---|---|---|
| lerobot/stanford_robocook | image_1 | 462.1 | 2.311 | 0.48 | fixed |
| lerobot/stanford_robocook | image_2 | 456.2 | 2.281 | 0.706 | fixed |
| BitRobot/berkeley-frodobots-lerobot-7k | front | 329.7 | 3.297 | 0.421 | fixed |
| IPEC-COMMUNITY/taco_play_lerobot | rgb_static | 328.6 | 4.929 | 0.523 | fixed |
| RoboCOIN/AI2_Alphabot_2_stamp_document | cam_front_chest_rgb | 305.2 | 9.155 | 0.57 | fixed |
| RoboCOIN/Airbot_MMK2_organize_plate | cam_left_wrist_rgb | 272.0 | 8.159 | 0.544 | wrist |
| zekaiwang/trex_dataset | head_left | -208.2 | -6.247 | 0.604 | fixed |
| RoboCOIN/Galbot_G1_fold_clothes_1 | cam_left_wrist_rgb | 197.1 | 5.914 | 0.481 | wrist |
| RoboCOIN/AI2_Alphabot_2_stamp_document | cam_left_wrist_rgb | 186.5 | 5.595 | 0.684 | wrist |
| Yeshun-weston/eval_so101_50ep_3m | front | 149.9 | 4.498 | 0.548 | fixed |
| Hailey-5-2026/test3_20ep_20260910_112445 | front | -146.7 | -4.401 | 0.547 | fixed |
| CarolinePascal/grabette-april-tag-0 | right_cam0 | 142.8 | 7.139 | 0.467 | fixed |

## 4. 이상 신호

- 깃발이 하나라도 선 데이터셋: 125/197 (63%).

| 깃발 | 데이터셋 수 | 예 |
|---|---|---|
| 영상 같은 프레임 반복 | 61/197 (31%) | 08semi/tika1, AlexanderBravoWeber/Put_marker_in_box_20261005_123442, AnonymousMouse404/Red_domino2_20260629_140019, AutoRLBench/armnet_c01n-rlt5k-20261122_train_92 |
| 상태 튐 | 20/197 (10%) | BitRobot/HIW-500-LeRobot, BitRobot/berkeley-frodobots-lerobot-7k, LennartMnd/first_record, RoboCOIN/AI2_Alphabot_2_pick_stirring_rod |
| state가 1~2프레임 전 action 복사본 | 20/197 (10%) | GT-111/agibotworld_alpha_v3_eef, RoboCOIN/AI2_Alphabot_2_arrange_teaset, RoboCOIN/AI2_Alphabot_2_clink_glasses, RoboCOIN/AI2_Alphabot_2_heat_test_tube |
| 안 움직이는 상태 차원 | 15/197 (8%) | 08semi/tika1, ConnorJiang/qg_act_rm75_to_seal, GT-111/agibotworld_alpha_v3_eef, IPEC-COMMUNITY/language_table_lerobot |
| 상태 멈춤 | 14/197 (7%) | AutoRLBench/armnet_c01n-rlt5k-20261122_train_92, AutoRLBench/armnet_c03-dsrl-20261119b_train_200, CarolinePascal/grabette-april-tag-0, Jasonstephane/diffusion_of_scissor_to_test_the_cube10 |
| state가 action 복사본 | 12/197 (6%) | ConnorJiang/qg_act_rm75_to_seal, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_heat_burger, RoboCOIN/Agilex_Cobot_Magic_heat_sandwich |
| 에피소드 통계 불일치 | 7/197 (4%) | RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown, RoboCOIN/Agilex_Cobot_Magic_heat_burger, RoboCOIN/Agilex_Cobot_Magic_heat_sandwich, RoboCOIN/Agilex_Cobot_Magic_make_sandwiche |
| 검은 프레임 | 5/197 (3%) | IPEC-COMMUNITY/bridge_orig_lerobot, Qu3tzal/bridgev2, adityx23/Pi-Atlas-Full, jesbu1/bridge_v2_lerobot |
| 영상 프레임 수≠데이터 줄 수 | 4/197 (2%) | alicheraghi/robot-arm, andnetdeboer/Move_The_Pepsi_Box_gripper_measured_lead6_inpainted, luckyrobots/so100_pickandplace_teleop, periphanes/droid_filter_lerobot |
| 쿼터니언 부호 뒤집힘 | 2/197 (1%) | IPEC-COMMUNITY/fractal20220817_data_lerobot, IPEC-COMMUNITY/furniture_bench_dataset_lerobot |
| 영상 프레임 없는 줄 | 1/197 (1%) | periphanes/droid_filter_lerobot |
| timestamp 빠진 프레임 | 1/197 (1%) | periphanes/droid_filter_lerobot |

- 상태 값이 바로 앞 프레임과 똑같은 비율(데이터셋별): 중앙 0.067, 90% 0.466. 30% 넘는 곳 15개: IPEC-COMMUNITY/roboturk_lerobot 1.0, sakufff/so100_test_2 0.8862, Waffle0829/lekiwi_spin_cycle 0.741, naosu00roboma/so101_pick_place 0.7356, brandonyang/robot-umi-lidar3d-e2e 0.6715, RoboCOIN/Agilex_Cobot_Magic_storage_towel 0.6382, CelerySticks/TracingCurvedTouchingDatatest_20260825_180507 0.6346, RoboCOIN/Agilex_Cobot_Magic_fold_towel_brown 0.601


- 움직이는 동안 같은 영상 프레임이 나온 비율(카메라별): 2% 넘는 카메라 83/363 (23%), 10% 넘는 카메라 37/363 (10%).

| 데이터셋 | 카메라 | 움직이는 동안 같은 프레임 | 전체 같은 프레임 | 검은 프레임 |
|---|---|---|---|---|
| IPEC-COMMUNITY/bridge_orig_lerobot | image_3 | 76.8% | 74.7% | 688 |
| IPEC-COMMUNITY/bridge_orig_lerobot | image_2 | 45.3% | 44.0% | 405 |
| Qu3tzal/bridgev2 | image_1 | 45.3% | 44.1% | 427 |
| jesbu1/bridge_v2_lerobot | image_1 | 45.3% | 44.1% | 427 |
| naavox/move_clutter_combined_384_2 | overhead_camera | 42.9% | 43.2% | 0 |
| salmonHan/record-test_20260528_012035 | front | 32.1% | 33.3% | 0 |
| Qipei/Task_woodjoint_connect_sheet_10 | cam_high | 30.9% | 33.4% | 0 |
| Qipei/Task_data_scaling03_06 | cam_high | 30.6% | 29.6% | 0 |
| Qipei/Task_data_scaling03_06 | cam_left_wrist | 29.5% | 29.8% | 0 |
| Qipei/Task_woodjoint_connect_sheet_10 | cam_left_wrist | 28.5% | 29.3% | 0 |
| robot-learning-group47/eval_try_step7000_red | camera1 | 26.7% | 28.9% | 0 |
| Jasonstephane/diffusion_of_scissor_to_test_the_cube10 | tuy | 26.2% | 30.4% | 0 |

상태 튐·쿼터니언 뒤집힘 사례(튄 횟수가 많은 순):

| 데이터셋 | 튐 | 쿼터니언 뒤집힘 | 많이 튄 값 | 예(앞·튄 값·뒤, 작동 범위) |
|---|---|---|---|---|
| IPEC-COMMUNITY/furniture_bench_dataset_lerobot | 0 | 261 |  |  |
| IPEC-COMMUNITY/fractal20220817_data_lerobot | 0 | 20 |  |  |
| robot-lev/reassemble | 564 | 0 | 14 486, 19 46, 18 18 | 14: [-0.771, 0.3002, -0.8702] (범위 4.9393) |
| RoboCOIN/Galbot_G1_bag_table_trash_1 | 414 | 0 | base_vel_angular_z_rad_s 136, base_vel_x_m_s 127, base_vel_y_m_s 126 | base_vel_angular_z_rad_s: [0.0053, 0.0187, 0.0045] (범위 0.05) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_13 | 104 | 0 | head_joint_2_rad 102, left_leg_joint_4_rad 1, right_leg_joint_5_rad 1 | head_joint_2_rad: [-0.0011, -0.0008, -0.0011] (범위 0.0019) |
| BitRobot/HIW-500-LeRobot | 89 | 0 | kLeftAnkleRoll.q 35, kRightAnkleRoll.q 28, kRightHipYaw.q 22 | kLeftAnkleRoll.q: [0.118, 0.1732, 0.124] (범위 0.2247) |
| lerobot/xarm_push_medium | 46 | 0 | motor_3 45, motor_1 1 | motor_3: [0.8514, 0.8384, 0.849] (범위 0.0245) |
| BitRobot/berkeley-frodobots-lerobot-7k | 41 | 0 | accelerometer_x 16, wheel_rpm_2 8, wheel_rpm_0 6 | accelerometer_x: [0.7082, -0.3104, 0.816] (범위 2.655) |
| RoboCOIN/Galbot_G1_line_trash_can | 29 | 0 | torso_joint_5_rad 24, torso_joint_4_rad 5 | torso_joint_5_rad: [0.0003, 0.0017, 0.0002] (범위 0.001) |
| rbtrprjkt/L-shape-tracing | 21 | 0 | left_carriage_joint.eff 6, joint_2.eff 5, joint_5.eff 5 | left_carriage_joint.eff: [-69.5389, -183.0339, -50.4681] (범위 96.2847) |
| RoboCOIN/Galbot_G1_load_floor_trash_3 | 20 | 0 | torso_joint_5_rad 20 | torso_joint_5_rad: [0.0006, -0.0001, 0.0005] (범위 0.0017) |
| RoboCOIN/Leju_Kuavo_4_moving_parts_2 | 13 | 0 | right_leg_joint_1_rad 8, left_leg_joint_1_rad 1, left_leg_joint_5_rad 1 | right_leg_joint_1_rad: [-0.0644, -0.0786, -0.0657] (범위 0.0646) |
| RoboCOIN/Leju_Kuavo_4_moving_parts_3 | 5 | 0 | right_leg_joint_1_rad 3, right_leg_joint_4_rad 1, head_joint_2_rad 1 | right_leg_joint_1_rad: [0.0001, 0.0136, -0.0009] (범위 0.0617) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_12 | 5 | 0 | left_hand_joint_1_rad 1, left_hand_joint_3_rad 1, left_hand_joint_4_rad 1 | left_hand_joint_1_rad: [1.6406, 0.9774, 1.5184] (범위 1.7453) |
| RoboCOIN/Leju_Kuavo_4_sensor_card_swiping_15 | 5 | 0 | left_leg_joint_5_rad 2, left_leg_joint_6_rad 1, right_leg_joint_5_rad 1 | left_leg_joint_5_rad: [-0.4602, -0.3736, -0.4436] (범위 0.104) |

## 4-1. 같은 원본의 변환판 비교 (DROID·Bridge)

| 데이터셋 | 형식 | fps | action 이름(앞부분) | 명령→상태 | 상관 | 영상 어긋남 ms |
|---|---|---|---|---|---|---|
| IPEC-COMMUNITY/bridge_orig_lerobot | v2.0 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 291.3 ms | 0.479 | image_3 undetermined, image_2 80.5 |
| IPEC-COMMUNITY/droid_lerobot | v2.0 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 498.7 ms | 0.419 | exterior_image_1_left 27.1, wrist_image_left 1.2 |
| Qu3tzal/bridgev2 | v2.1 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 592.6 ms | 0.422 | image_0 52.6, image_1 23.2 |
| allenai/MolmoAct2-DROID-Dataset | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 221.4 ms | 0.868 | exterior_1_left 1.7, wrist_left -2.2 |
| cadene/droid | v2.1 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 562.8 ms | 0.411 | exterior_image_2_left 47.0, wrist_image_left 5.9 |
| cadene/droid_1.0.1 | v2.1 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 229.1 ms | 0.907 | exterior_1_left 25.0, wrist_left -14.6 |
| cadene/droid_1.0.1_v30 | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 226.3 ms | 0.898 | exterior_1_left 18.3, wrist_left -4.3 |
| jesbu1/bridge_v2_lerobot | v2.0 | 5.0 | x, y, z, roll, pitch, yaw, gripper | 592.6 ms | 0.422 | image_0 50.8, image_1 16.8 |
| lerobot/droid_1.0.1 | v3.0 | 15.0 | joint_0, joint_1, joint_2, joint_3, joint_4, joint_5, joint_6 | 226.8 ms | 0.896 | exterior_1_left 16.4, wrist_left -3.2 |
| lerobot/droid_100 | v3.0 | 15.0 | motor_0, motor_1, motor_2, motor_3, motor_4, motor_5, motor_6 | 622.2 ms | 0.334 | exterior_image_1_left 32.8, wrist_image_left -0.2 |
| periphanes/droid_filter_lerobot | v2.1 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 502.2 ms | 0.378 | secondary 65.2, wrist 0.4 |
| saaduddinM/rbo_oxe_base_droid_lerobot | v2.0 | 15.0 | x, y, z, roll, pitch, yaw, gripper | 526.9 ms | 0.389 | image 0.2 |

## 5. 단위·좌표계·보정 표기

| 항목 | 비율 |
|---|---|
| action/state 이름에 단위(rad, deg, m 등) | 42/197 (21%) |
| README 에 단위 언급 | 48/197 (24%) |
| 둘 중 하나라도 | 49/197 (25%) |
| 이름에 좌표계(base, world, tcp 등) | 1/197 (1%) |
| README 에 좌표계 언급 | 44/197 (22%) |
| 둘 중 하나라도 | 45/197 (23%) |
| 보정(calibration) 파일 또는 언급 | 5/197 (3%) |
| 그중 저장소에 보정 파일 | 2/197 (1%) |
| README 가 LeRobot 기본 틀뿐 | 136/197 (69%) |

- 라이선스: apache-2.0 181, mit 8, cc-by-4.0 5, 없음 2, cc-by-nc-sa-4.0 1.

## 6. 상위 100 vs 무작위 100

| | 잰 수 | timestamp 계산값 | 명령→상태 판정 | 명령→상태 중앙 ms | 이상 깃발 | 단위 표기 | 보정 표기 |
|---|---|---|---|---|---|---|---|
| 상위 | 99 | 98/99 (99%) | 41/99 (41%) | 116.1 | 72/99 (73%) | 49/99 (49%) | 4/99 (4%) |
| 무작위 | 98 | 98/98 (100%) | 60/98 (61%) | 107.0 | 53/98 (54%) | 0/98 (0%) | 1/98 (1%) |

## 7. 검증: 인위 지연을 넣고 되찾기

state(명령→상태) 또는 영상 motion energy(영상→상태)를 −5, −3, −1, −0.5, +0.5, +1, +1.5, +2.5, +3, +5 프레임 옮기고(부분 프레임은 3차 스플라인), 추정값이 그만큼 움직이는지 봤다. 오차 = (옮긴 뒤 추정 − 원래 추정) − 넣은 지연.

| 데이터셋 | 대상 | 에피소드 | 평균 절대 오차(프레임) | ms | 95% | 최대 | 0.25프레임 안 | 데이터셋 중앙값 기준 최대 오차 |
|---|---|---|---|---|---|---|---|---|
| lerobot/svla_so101_pickplace (30.0fps) | 명령→상태 | 50 | 0.024 | 0.79 | 0.089 | 0.128 | 100% | 0.06프레임 (2.01 ms) |
| lerobot/svla_so101_pickplace (30.0fps) | 영상 up(fixed) | 50 | 0.074 | 2.47 | 0.188 | 0.329 | 99% | 0.084프레임 (2.82 ms) |
| lerobot/svla_so101_pickplace (30.0fps) | 영상 side(fixed) | 50 | 0.051 | 1.7 | 0.173 | 0.327 | 99% | 0.059프레임 (1.96 ms) |
| lerobot/aloha_static_coffee (50.0fps) | 명령→상태 | 50 | 0.045 | 0.9 | 0.177 | 0.4 | 98% | 0.039프레임 (0.79 ms) |
| lerobot/aloha_static_coffee (50.0fps) | 영상 cam_high(fixed) | 13 | 0.045 | 0.9 | 0.191 | 0.391 | 98% | 0.052프레임 (1.03 ms) |
| lerobot/aloha_static_coffee (50.0fps) | 영상 cam_left_wrist(wrist) | 13 | 0.079 | 1.58 | 0.296 | 1.453 | 91% | 0.254프레임 (5.08 ms) |
| campa-rabb/so100_50ep (30.0fps) | 명령→상태 | 24 | 0.007 | 0.22 | 0.023 | 0.417 | 100% | 0.002프레임 (0.05 ms) |
| campa-rabb/so100_50ep (30.0fps) | 영상 laptop(fixed) | 8 | 0.061 | 2.02 | 0.392 | 0.781 | 90% | 0.011프레임 (0.36 ms) |
| campa-rabb/so100_50ep (30.0fps) | 영상 phone(fixed) | 8 | 0.04 | 1.35 | 0.181 | 0.881 | 98% | 0.007프레임 (0.24 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | 명령→상태 | 24 | 0.0 | 0.0 | 0.0 | 0.0 | 100% | 0.0프레임 (0.0 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | 영상 cam_head_rgb(fixed) | 20 | 0.701 | 23.37 | 0.27 | 22.854 | 94% | 0.079프레임 (2.64 ms) |
| RoboCOIN/Agilex_Cobot_Magic_storage_towel (30.0fps) | 영상 cam_right_wrist_rgb(wrist) | 24 | 0.085 | 2.82 | 0.134 | 4.13 | 98% | 0.043프레임 (1.43 ms) |

## 8. 방법의 한계

- **절대값의 뜻.** 명령→상태 지연은 "Δaction과 Δstate의 상관이 가장 큰 시차"다. 통신 지연만이 아니라 서보가 따라가는 시간(동역학)이 함께 들어간다. 인위 지연 복원 시험으로는 이 추정이 시차 변화를 0.1프레임 안팎으로 따라간다는 것을 확인했을 뿐이다. 절대값은 DROID 한 곳에서만 하드웨어 시각과 맞춰 봤다(`report/ground_truth.md`): 영상 어긋남은 고정 카메라 26 ms 작게(정답 57 ms 기준)~15 ms 크게(하한 16 ms 기준), 손목 카메라 19~60 ms 작게 읽었다. 다른 로봇·카메라에서 같은 크기로 치우친다는 근거는 없다.
- **카메라끼리 비교.** 같은 시각으로 찍힌 카메라도 감사기 값은 수십 ms 다를 수 있다(DROID 손목·고정 34 ms). 카메라 사이 40 ms 안쪽 차이는 말하지 않는다.
- **fps 표기.** ms 는 `info.json` fps 로 바꾼다. 실제 주기가 다르면 그만큼 틀린다(DROID: 표기 15 fps, 실제 14.3 Hz → 5% 작게).
- **action의 뜻이 데이터셋마다 다르다.** 리더 암 관절값, 정책 출력, 좌표 목표, 변화량(delta)이 모두 `action`이라는 같은 이름으로 들어 있다. 같은 DROID 원본도 변환판에 따라 관절 목표(약 225 ms, 상관 0.9)와 좌표 목표(약 500 ms, 상관 0.4)로 갈렸다. 좌표 목표나 변화량 데이터셋의 숫자는 지연이라기보다 제어 방식 차이로 읽어야 한다.
- **motion energy가 속는 경우.** 화면 차이의 평균이라 로봇 말고 움직이는 것이 있으면 섞인다: 텔레오퍼레이션 리더 암이나 사람 손이 화면에 보일 때, 카메라 흔들림, 조명 깜빡임, 자동 노출, 화면 속 다른 사람. 손목 카메라는 카메라 자체가 움직여 장면 전체가 바뀌므로 관절 속도와 관계가 더 복잡하다. 로봇이 화면에서 작게 보이는 고정 카메라는 상관이 낮아 '판정 못 함'이 많다.
- **표본.** v3.0은 첫 데이터 파일 앞쪽 에피소드만, v2.x는 24개만 봤다. 카메라는 2대까지. 녹화 초기에만 생기거나 특정 날짜 녹화분에만 있는 문제는 놓칠 수 있다.
- **합성 timestamp.** timestamp가 계산값이면 실제 지터나 빠진 프레임은 데이터에 남아 있지 않다. 이번 실측은 지터가 없다는 증거가 못 된다. 지터가 있었는지는 데이터만으로 알 수 없다.
- **분류.** robot_type 표기가 제각각이라 로봇 계열은 이름 규칙으로 묶었다(대략값). 시뮬레이션은 이름, 태그, robot_type으로 먼저 거르고 감사 뒤 README로 5개를 더 찾아 바꿨지만 더 남아 있을 수 있다. 사람이 손에 들고 기록하는 장치(UMI형, grabette 등) 데이터셋도 몇 개 섞여 있다. 단위와 좌표계 표기는 이름과 README 낱말 검색이라 README가 info.json을 그대로 붙인 경우도 "표기 있음"으로 셌을 수 있다.
- **영상 같은 프레임 반복.** 압축 영상에서 "완전히 같은 프레임"은 카메라가 새 프레임을 못 줬거나(실제 카메라 fps < 기록 fps) 인코더가 변화 없는 장면을 그대로 둔 경우다. 로봇이 움직이는 동안만 셌지만 화면 밖에서만 움직이는 경우는 구별하지 못한다.

## 9. 다음에 잴 것

1. **정답이 있는 데이터 더 늘리기.** DROID(Franka·ZED) 다음으로 SO-101을 직접 녹화(화면에 LED와 타이머를 넣어 영상 시각 기준을 만듦)해 30 fps 웹캠에서의 치우침을 잰다. 고정 카메라는 화면에서 로봇만 잘라 사람·물체 움직임을 빼는 시험을 한다.
2. **어긋남이 학습에 주는 영향.** 같은 데이터셋에 영상 시차를 0, 1, 3프레임 넣고 작은 정책(ACT 등)을 학습해 성공률과 행동 지연을 비교한다. "몇 프레임부터 문제인가"가 나오면 감사기 기준선이 된다.
3. **범위 넓히기와 추적.** 200개 → 2,000개, 같은 원본의 변환판끼리 비교(DROID, Bridge 여러 판), 날짜별 녹화 묶음 비교, 그리고 카메라별 실제 fps(같은 프레임 반복 주기)와 롤링 셔터를 따로 잰다.

## 부록: 파일

- 감사기: `audit.py`(데이터셋 하나), `validate.py`(인위 지연 검증), `select_targets.py`·`select_more.py`(대상 고르기·시뮬레이션 대체), `run_all.py`(묶어 돌리기), `rerun.sh`·`refresh_state.py`(코드 고친 뒤 다시 재기), `summarize.py`·`gen_report.py`(모아 보기).
- 대상 목록: `lists/targets.jsonl`(200개, 상위·무작위 표시), `lists/targets_meta.json`(시드·훑은 범위), `lists/screen.jsonl`(거른 기록), `lists/excluded_sim.json`(뺀 시뮬레이션 5개).
- 결과: `results/*.json`(데이터셋마다), `report/summary.csv`, `report/stats.json`, `report/validation.json`.
- 측정 중 감사기를 고친 이력은 `git log` 에 있다. 고치기 전에 잰 결과는 모두 최종 코드로 다시 재거나(26개 전체, `results_old/` 에 옛 결과), 상태 튐만 데이터를 다시 받아 새 기준으로 고쳤다.
