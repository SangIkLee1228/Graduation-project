# 자연어 질의 → 호텔 Semantic ID 파일럿 (2026-12-02)

기준 커밋은 d849d59다. 정적 런던 카탈로그에 있는 호텔을 영어 선호 문장으로 찾는 과제다. 시간 분할로 다음 방문을 예측하는 과제와 평가 단위가 다르다.

## 포스터에 사용할 결과

| 방법 | NDCG@10 | Recall@5 | Recall@10 | Recall@20 |
|---|---:|---:|---:|---:|
| MostPopular | .292 | .0070 | .0082 | .0200 |
| BM25 | .310 | .0066 | .0140 | .0279 |
| BM25 + SID 재정렬 | .320 | .0068 | .0151 | .0289 |
| Trie 조건부 단어 빈도 모델 | .290 | .0053 | .0125 | .0257 |

**English caption.** On a static catalog of 1,026 London hotels, BM25 with Semantic ID reranking achieved a mean NDCG@10 of 0.320 across six English preference queries. Relevance was approximated using guest subratings from reviews excluded from profile inputs. Each facet had one query. All four methods missed the relevant hotels in the top ten on the value-for-money query.

## 데이터와 실험 조건

- 사람이 평가한 질의–호텔 쌍 대신 명시적으로 작성한 영어 문장 6개를 사용했다. 청결, 서비스, 가성비, 객실, 위치, 수면에 각각 하나씩 대응한다. 질의는 코드의 QUERIES에 고정했다. 실제 사용자 로그나 한국어 대화 평가 자료는 없다.
- 원자료 728,655행 중 프로파일 샘플과 리뷰 본문 SHA-256이 같은 29,531행을 제외했다. 저자 누락·무효 문자열 21,028행을 더 제외했다. 나머지를 저자 문자열 해시 첫 바이트의 홀짝으로 나눴다. 짝수 쪽 339,166행은 인기 산정에만, 홀수 쪽 338,930행은 관련도 판정에만 사용했다. 분할은 실제 인물의 신원 분리를 보장하지 않는다.
- 홀수 쪽에서 6개 항목 모두 유효 점수 10건 이상인 호텔 1,026곳을 공통 후보로 고정했다. 해당 항목 평균 4.5/5 이상을 관련 호텔로 정했다. 관련 호텔 수는 위 항목 순서로 341, 234, 100, 160, 439, 194곳이다. 여러 호텔이 정답이다. 지표는 질의별 이진 관련도 기준 매크로 평균이다. 평가 자료를 보고 후보를 선정했으므로 리뷰가 많은 호텔에 치우친다.
- 검색 문서는 기존 호텔명과 프로파일이다. 평가 시점은 고정 카탈로그 구축 후로 두었다. 문서와 ID는 후보 모두에 대해 알려져 있다. 프로파일과 정답용 리뷰 본문은 분리했지만 프로파일용 리뷰 선정 자체가 전체 기간과 평점을 사용했다. 신규 호텔 일반화나 과거 시점 예측에는 사용할 수 없다. 질의가 6개뿐이어서 별도 검증셋 튜닝이나 통계적 우위 판정은 수행하지 않았다.
- BM25는 서비스의 Catalog.bm25를 사용했다. 문서빈도는 원 서비스와 같은 1,619개 호텔에서 산정하고 공통 후보만 순위화했다. SID 재정렬은 상위 40개에 서비스의 SemanticIDRanker를 적용했다. LLM 해석이나 필수 조건 필터는 이 비교에 포함하지 않았다. 동점은 호텔 ID 문자열 오름차순이며 재정렬은 BM25 순서를 우선한다.
- Trie NB는 호텔명·프로파일의 단어 빈도를 해당 K-means SID 경로의 각 접두사에 누적한 경량 생성 모델이다. 각 단계에서 유효한 자식의 질의 단어 우도를 계산한다. 루트 단어분포로 스무딩(강도 50)하고 형제 사이에서 정규화한다. 네 단계의 로그 조건부확률 합으로 호텔을 순위화한다. 네 토큰 뒤 종료가 결정되며 모든 유효 경로를 열거한다. 저장 모델을 다시 읽어 모든 질의에서 후보 집합 일치와 확률 합 1을 검사했다. 단어 순서와 부정 표현에 취약하다. 학습 신호는 문서–ID 대응뿐이다. 웹에 연결된 모델이나 신경망 생성 모델의 실적으로 해석하면 안 된다.

## SID 및 서비스 감사

2017년까지 학습, 2018년 검증, 2019년 시험은 기존 08_make_views.py의 전역 연도 조건이다. 프로파일 샘플 29,524건 중 19,381건이 2018~2019년이며 1,418개 호텔에 해당한다. 이 분할을 쓰려면 시점별 입력부터 재생성해야 한다. 원자료 재집계는 기존 training_readiness.json의 g186338 항목 전체와 일치했다.

저장된 sentence-T5 임베딩에서 정규화 통계를 복원하고 기존 RQ-VAE 체크포인트와 행 매핑으로 4토큰 ID 1,619개를 재현했다. 같은 첫 토큰인 호텔 쌍의 평균 cosine은 .916 (22,393쌍), 다른 쌍은 .886이다. 세 토큰이 모두 같으면 2쌍뿐이다. K-means 그룹도 동일 sentence-T5 공간에서 측정했다. 자체 MiniLM 공간과 코드북 재현, 신규 호텔의 C4 안정성은 보완 필요하다.

격리 Redis에서 기존 서버 테스트 12개, 신규 평가 테스트 3개 통과. 프런트 빌드와 compose 설정 검사 통과. 실행 중인 localhost 사이트에서 새 Chrome 세션으로 Luxia 및 Redis 경유 2턴을 확인했다. 첫 결과 6949720, 1440149, 209156에서 첫 카드를 제외한 뒤 1440149, 209156, 3299696을 표시했다. 첫 실행에서 제외 칩이 추가되어 기존 조건 배열 완전 일치 검사가 실패했다. 검사식을 기존 조건 유지와 첫 호텔 제외로 수정하고 재실행해 통과했다.

## 재현

저장소 루트에서 실행한다. 평가 실행은 비어 있는 새 경로를 요구한다. 기존 서버용 .venv와 연구용 환경을 구분한다.

```sh
raw=data/raw/hotelrec_geo_186338.json
run=experiments/codex_gen_query_pilot_reproduction
mkdir -p "$run"
UV_PROJECT_ENVIRONMENT="$run/venv" uv sync --locked --extra evaluation
py="$run/venv/bin/python"
"$py" scripts/analysis/analyze_training_readiness.py --input "$raw" --output "$run/readiness.json"
"$py" -m scripts.analysis.audit_catalog_snapshot > "$run/catalog.json"
"$py" -m scripts.evaluation.query_pilot "$raw" "$run/pilot"
"$py" -m unittest scripts.evaluation.test_query_pilot -v
"$py" -m scripts.evaluation.plot_query_pilot "$run/pilot/evaluation.json" "$run/panel.png"
docker compose config --quiet
(cd frontend && npm run build)
(
  set -e
  audit_redis=$(docker run --rm -d -p 127.0.0.1::6379 redis:7.4-bookworm)
  trap 'docker stop "$audit_redis" >/dev/null' EXIT
  TEST_REDIS_URL="redis://$(docker port "$audit_redis" 6379/tcp)/15" .venv/bin/python -m unittest discover -s server/tests -v
)
# localhost:5173 프런트와 실제 API, Chrome이 준비된 상태에서 실행
"$py" -m scripts.evaluation.web_smoke --url http://localhost:5173
```

다음 우선순위는 범위가 다양한 실제 질의를 수집하고, 검색 결과의 시스템 이름과 순위를 가린 상태에서 복수 호텔의 관련도를 사람이 평가하는 것이다. 질의 의도와 패러프레이즈 단위로 검증·최종 평가 세트를 분리하고, 고정 평가기로 다시 비교해야 한다. 신경망 학습과 서비스 교체는 그 이후 판단할 수 있다.

## 코드 정리 후 확인 (2026-12-03)

실행 환경은 `pyproject.toml`의 evaluation extra와 `uv.lock`으로 고정한다.
query pilot 재실행에서 기존 1,026개 후보, 질의별 순위, 관련도 및 모든 지표가 일치했다.
새 evaluation.json에는 원자료·프로파일 샘플·카탈로그·평가 코드·서버 검색 코드의 SHA-256과 실행 설정이 추가된다.
웹 smoke 코드는 `--url`을 지원하며 모듈을 가져오거나 `--help`를 실행할 때 브라우저를 열지 않는다.
웹 smoke 실행은 실제 로컬 API·Redis·Luxia 설정과 Chrome을 필요로 하며 LLM 호출을 발생시킨다.
이번 정리에서는 모의 LLM 서버 테스트와 평가 재현을 검증했다. 실제 웹 smoke의 실행 기록은 앞선 2026-12-02 확인에 해당한다.
