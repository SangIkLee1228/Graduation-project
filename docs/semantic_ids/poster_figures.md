# 포스터 분석 그림 재현

이 문서는 포스터에 사용한 C1 군집 TF-IDF 그림과 C1/C2/C3 t-SNE SVG의 재현 방법을 설명한다.
실행 코드는 `scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py`에 있다.

## 환경

그림만 재현할 때는 다음 명령으로 사용 당시 버전을 지정할 수 있다.
다음 명령의 마지막 `keywords`를 `tsne-trace`로 바꾸면 두 번째 그림을 만든다.

```sh
uv run --no-project --python 3.12 \
  --with-requirements scripts/analysis/semantic_ids/rq_kmeans/poster_figures_requirements.txt \
  python scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py keywords
```

저장소 루트에서 Python 3.12와 기존 `uv.lock` 환경을 사용한다.

```sh
uv sync --locked
```

모델 다운로드 없이 그림 두 개를 재현할 수 있다. TF-IDF 분석은 기존 NumPy·scikit-learn·Matplotlib·Seaborn 의존성을 사용한다.
PNG 윤곽 변환에는 `vtracer==1.0.0`이 추가로 필요하며 아래 명령이 해당 실행에 제공한다.

## C1 군집별 키워드

```sh
uv run python scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py keywords
```

입력은 `data/processed/hotel_profiles.json`과
`artifacts/semantic_ids/rq_kmeans/hotel_semantic_ids_twkim.json`이다.
기존 분석 모듈의 `load_data`와 `_keyword_figure`를 재사용한다.
1,619개 호텔의 프로파일을 C1 코드별로 합친 뒤, 군집 문서 간 TF-IDF를 계산한다.
최대 300개 단어, 영문 4글자 이상 토큰, 기존 불용어, 군집별 상위 6개 단어라는 설정을 유지한다.
동점 부근의 단어 선택·정렬은 기존 NumPy argsort 동작을 따르므로 라이브러리 버전에 따라 달라질 수 있다.

출력은 SVG·PDF·300dpi PNG와 `keywords_run.json`이다.
SVG의 글자는 경로로 저장된다.

## 기존 t-SNE 그림의 SVG

```sh
uv run --with vtracer==1.0.0 python scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py tsne-trace
```

입력은 Git에 보존된 `reports/semantic_ids/rq_kmeans/fig_b_tsne_levels.png`다.
출력은 `fig_b_tsne_levels_outlined.svg`와 `tsne-trace_run.json`이다.
원본 이미지의 점 배치·범례·문구를 윤곽 경로로 변환한다.
점과 글자의 경계에는 변환 오차가 생길 수 있다.
이 실행은 임베딩 추론이나 t-SNE 계산을 수행하지 않으며, 좌표 재계산 실험과 구분해서 인용해야 한다.
원본에 포함된 의미축에 대한 해석 문구도 함께 보존된다.

원래 t-SNE 계산은 `analyze_level_semantics_twkim.py`의 `fig_b_tsne_levels`에 있다.
MiniLM 임베딩, perplexity 30, random_state 42, max_iter 1000을 사용하며
같은 좌표를 C1/C2/C3로 색칠한다. 당시 2차원 좌표는 별도 파일로 보존되지 않았다.

## 출력 위치와 검증

기본 출력 폴더는 Git에서 제외된 `experiments/codex_gen_poster_figures/`다.
다른 폴더는 `--output-dir`로 지정한다. 입력 경로 옵션도 `--help`에서 확인할 수 있다.
두 실행은 같은 기본 폴더에서 사용할 수 있고, 같은 그림을 다시 실행할 때는 새 폴더를 지정한다.

```sh
uv run python scripts/analysis/semantic_ids/rq_kmeans/export_poster_figures.py keywords --output-dir experiments/codex_gen_poster_figures_run2
```

기존 출력과 파일명이 충돌하면 실행 전에 중단한다. 각 실행 JSON에는 입력·출력 SHA-256,
실제 라이브러리 버전과 설정이 기록된다. SVG 내부의 래스터 이미지 유무도 확인한다.
코드 가져오기만으로 모델을 다운로드하거나 실행 결과 폴더를 만들지 않는다.

이 작업에 사용한 환경은 Python 3.12, NumPy 2.5.5, scikit-learn 1.9.1,
Matplotlib 3.11.2, Seaborn 0.13.2, vtracer 1.0.0이다.
Matplotlib 버전과 폰트에 따라 여백·글자 모양은 이전 PNG와 다를 수 있다.
