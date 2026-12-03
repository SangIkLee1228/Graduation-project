# 실험 코드 안내

실험은 저장소 루트에서 Python 모듈로 실행한다. 새 결과는 `experiments/codex_gen_.../`에 저장한다.
전체 실행 결과와 환경은 `.gitignore`의 experiments/ 규칙으로 로컬에 보관한다.

| 실험 | 실행 모듈 | 입력과 결과 |
|---|---|---|
| 카탈로그 감사 | `scripts.analysis.audit_catalog_snapshot` | 샘플 리뷰 시점, 입력 해시, RQ-VAE 기존 ID 재현, 접두사 cosine |
| 질의 파일럿 | `scripts.evaluation.query_pilot` | 리뷰 세부 평점 대리 정답, 질의 6개, 순위·NDCG·Recall·Trie 모델 |
| 질의 결과 그림 | `scripts.evaluation.plot_query_pilot` | evaluation.json → 지정한 PNG/PDF/SVG |
| 동일 조건 양자화 비교 | `scripts.analysis.semantic_ids.controlled_comparison` | 같은 Sentence-T5 입력, 2개 코드 용량 × 3 seeds × 2개 방법 |
| 비교 집계·모델 검증 | `scripts.analysis.semantic_ids.summarize_controlled` | 저장 모델 재로딩, prefix 통계, 평균·표준편차, CSV·그림 |
| 실험 설정 표 | `scripts.analysis.semantic_ids.plot_controlled_configuration` | config.json → 윤곽 글자 SVG |
| 실제 웹 동작 확인 | `scripts.evaluation.web_smoke` | 실행 중인 서비스에서 추천과 후속 호텔 제외 확인 |
| 포스터 분석 그림 | `scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py` | TF-IDF 재계산 및 기존 t-SNE PNG 윤곽 변환 |

## 환경 준비

```sh
uv sync --locked --extra evaluation
```

연구 의존성과 서버·브라우저 검증 의존성은 pyproject.toml의 evaluation extra 및 uv.lock에 정의되어 있다.
다른 가상환경을 유지하려면 `UV_PROJECT_ENVIRONMENT=experiments/codex_gen_research_env`를 설정한 상태에서
`uv sync` 및 아래 `uv run` 명령을 실행한다.

## 필요한 데이터

Git에 저장된 입력은 호텔 프로파일·샘플 리뷰, Semantic ID JSON, 호텔 매핑,
`frontend/public/data/hotels.json`이다.
양자화 비교와 감사에는 `artifacts/semantic_ids/rqvae/hotel_embeddings.npy`와 `rqvae.pt`도 사용한다.
기존 추적 파일이 없는 체크아웃에서는 별도로 확보해야 한다.

query pilot의 원자료는 Git 제외 대상이다. 팀이 보관한 런던 중심부 g186338 원자료를
`data/raw/hotelrec_geo_186338.json`으로 준비하거나 명령의 첫 경로를 변경한다.

## 감사와 query pilot

```sh
mkdir -p experiments/codex_gen_evaluation
uv run --extra evaluation python -m scripts.analysis.audit_catalog_snapshot > experiments/codex_gen_evaluation/catalog_audit.json
uv run --extra evaluation python -m scripts.evaluation.query_pilot data/raw/hotelrec_geo_186338.json experiments/codex_gen_evaluation/query_pilot
uv run --extra evaluation python -m scripts.evaluation.plot_query_pilot experiments/codex_gen_evaluation/query_pilot/evaluation.json experiments/codex_gen_evaluation/query_pilot_panel.png
```

query pilot의 출력 폴더는 새 경로여야 한다. 호텔 문서와 SID로 학습하는 경량 Trie 단어 빈도 모델을 포함한다.
리뷰 세부 평점은 관련도 대리 정답이다. 사람이 판정한 질의–호텔 정답셋과 신경망 생성 모델은 후속 과제다.
구체적인 질의·후보 선정·분할·평가 범위는 [질의 파일럿](QUERY_PILOT.md)에 기록되어 있다.
재실행 JSON의 config에는 입력·코드 해시와 실행 조건이 들어간다.

## 동일 조건 비교

```sh
uv run --extra evaluation python -m scripts.analysis.semantic_ids.controlled_comparison --output experiments/codex_gen_sid_controlled
uv run --extra evaluation python -m scripts.analysis.semantic_ids.summarize_controlled experiments/codex_gen_sid_controlled
```

기본값은 200 epochs, seeds 42·43·44, permutations 200이다. CPU 스레드는 4개다.
`--epochs`, `--seeds`, `--permutations`로 실행 규모를 조절할 수 있다.
`--output`은 새 경로여야 한다. 기존 모델 검증·집계만 별도 위치에 저장하려면 다음처럼 실행한다.

```sh
uv run --extra evaluation python -m scripts.analysis.semantic_ids.summarize_controlled experiments/sid-controlled-20261202-v1 --output-dir experiments/codex_gen_sid_verification
```

이 마지막 예제에는 로컬의 기존 실험 폴더가 필요하다.
집계기는 저장 당시 입력·학습 코드의 해시, ID, 복원 벡터를 검사한다.
학습 코드를 바꾼 경우 해당 실행을 재학습하거나 당시 체크아웃에서 검증해야 한다.
조건과 해석은 [동일 조건 비교 실험](SEMANTIC_ID_CONTROLLED_EVALUATION.md)에 기록되어 있다.

## 테스트와 웹 smoke

```sh
uv run --extra evaluation python -m unittest scripts.evaluation.test_query_pilot scripts.analysis.semantic_ids.test_controlled_comparison -v
uv run --extra evaluation python -m unittest discover -s server/tests -v
```

첫 명령은 평가 관련 테스트 8개다. 두 번째 명령은 모의 LLM 기반 서버 테스트이며,
`TEST_REDIS_URL`이 있으면 Redis 통합 테스트도 수행한다. 테스트용 Redis 주소를 사용한다.

실제 웹 smoke에는 Chrome과 실행 중인 프런트·API·Redis, Luxia 키가 필요하다.
두 턴의 실제 LLM 요청이 발생하므로 해당 서비스가 준비된 상태에서 실행한다.

```sh
uv run --extra evaluation python -m scripts.evaluation.web_smoke --url http://localhost:5173
```

## 포스터 그림

[포스터 분석 그림 재현](semantic_ids/poster_figures.md)에 별도 버전 목록과 명령이 있다.
t-SNE SVG는 저장된 이미지의 윤곽 변환이며, TF-IDF 그림은 호텔 프로파일에서 다시 계산한다.

## 공유된 결과 스냅샷

[reports/codex_gen_experiments_20261203/](../reports/codex_gen_experiments_20261203/)에
검증한 query pilot의 상세 순위·관련도·지표와 controlled comparison의 설정·12회 결과·접두사 통계·요약표·그림을 저장했다.
provenance.json은 원래 로컬 산출물과 공유 사본의 SHA-256을 기록한다.
공유 JSON의 경로는 저장소 기준 경로로 정리했으며 지표 값은 보존했다.
이 결과를 만든 코드와 재현 명령은 위 모듈과 개별 실험 문서에 있다.

실험 설정 SVG 표는 다음 명령으로 만든다.

```sh
uv run --extra evaluation python -m scripts.analysis.semantic_ids.plot_controlled_configuration reports/codex_gen_experiments_20261203/controlled_comparison --output experiments/codex_gen_configuration.svg
```
