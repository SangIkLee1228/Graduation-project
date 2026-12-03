# HotelRec 기반 런던 호텔 추천 시스템 — 졸업 프로젝트

TripAdvisor 리뷰 데이터셋(HotelRec)을 이용해 런던 호텔에 대한 **Semantic ID** 기반 추천 시스템을 구현하는 학부 졸업 프로젝트입니다.

웹 데모는 호텔 목록을 탐색하고 대화를 통해 숙소를 추천합니다. 로컬 실행과 Luxia Cloud 설정은 [프런트엔드 실행 안내](frontend/README.md)를 참고하세요.

TIGER 등에서 제안된 Semantic ID 방식과 관계형 DB 기반 추천 기법을 결합하는 것을 목표로 하며, 전체 데이터 중 리뷰가 가장 많은 **런던(geo_id: g186338)** 데이터에 한정해 적용합니다.

---

## 디렉토리 구조

```
Graduation-project/
├── scripts/                       # 기존 스크립트: 처리 로직 유지
│   ├── preprocessing/             # 전처리·샘플링·데이터 분할
│   ├── profiles/                  # LLM 호텔 프로파일 생성
│   ├── semantic_ids/              # K-means RQ / RQ-VAE 생성 코드
│   └── analysis/                  # EDA / Semantic ID 분석 코드
├── data/
│   ├── raw/                       # 대용량 원본 (Git 제외)
│   ├── processed/                 # 정제 데이터·호텔 프로파일
│   └── splits/                    # 학습·검증·테스트 및 기존 용도별 뷰
├── artifacts/semantic_ids/        # 두 방식의 ID·임베딩·체크포인트
├── reports/
│   ├── eda/                       # all / london / london_core
│   ├── semantic_ids/              # rq_kmeans / rqvae 분석 그림
│   └── preprocessing/logs/        # 기존 실행 기록
├── docs/                          # 전처리·Semantic ID·후속 실험 문서
├── archives/                      # 기존 scripts/files.zip 보관
├── server/                        # 추천 API 서버 (FastAPI + PostgreSQL + Redis, Docker Compose)
├── frontend/                      # 웹사이트 데모 (React + Vite, 목업)
├── pyproject.toml, uv.lock        # uv 의존성 정의·고정 버전
├── .python-version                # Python 3.12
└── README.md
```

---

## 데이터셋

| 파일 | 크기 | 설명 |
|------|------|------|
| `data/raw/HotelRec.txt` | 47 GB | HotelRec 전체 리뷰 데이터 (50,264,531건). JSON 배열 형식. git 미포함 |
| `data/raw/Full_HotelRec.zip` | 14 GB | 위 파일의 압축본. git 미포함 |
| `data/raw/hotelrec_geo_186338.json` | 673 MB | g186338 (London England) 에 해당하는 리뷰만 사전 추출한 파일. git 미포함 |

### 레코드 구조

```json
{
  "hotel_url":      "Hotel_Review-g186338-d123456-Reviews-HotelName-London_England.html",
  "author":         "reviewer_id",
  "date":           "2018-05-01T00:00:00",
  "rating":         4.0,
  "title":          "Great stay",
  "text":           "The room was clean and ...",
  "property_dict":  {
    "service": 4.0, "cleanliness": 5.0, "value": 3.0,
    "location": 5.0, "rooms": 4.0, "sleep quality": 4.0
  }
}
```

### 전체 데이터 주요 통계 (02_validate.py 결과)

| 항목 | 값 |
|------|-----|
| 총 리뷰 수 | 50,264,531건 |
| 고유 호텔 수 | 365,057개 |
| 날짜 범위 | 2001-02 ~ 2019-09 |
| 평균 텍스트 길이 | 691자 |
| 평점 평균 | 4.15 / 5.0 |

---

## 프로파일 생성 및 데이터

| 파일 | 설명 |
|------|------|
| `scripts/preprocessing/smart_sampling.py` | 호텔별 리뷰를 최대 20개로 스마트 샘플링. 최신 리뷰 우선 + 평점 구간별 균등 샘플링(1점 2개, 2점 2개, 3점 4개, 4점 6개, 5점 6개). 입력: `hotelrec_geo_186338.json` |
| `scripts/profiles/generate_profiles.py` | 샘플링된 리뷰 20개를 LLM(GPT-4o-mini)에 전달해 호텔별 3문장 프로파일 생성. Luxia Cloud API 사용. `.env`에 `LUXIA_API_KEY` 필요 |
| `data/processed/hotel_profiles.json` | `generate_profiles.py` 출력. 호텔 URL → `{hotel_id, hotel_name, avg_rating, profile(3문장 텍스트)}` 매핑 |

### hotel_profiles.json 구조

```json
{
  "Hotel_Review-g186338-d123456-...html": {
    "hotel_id":      "123456",
    "hotel_name":    "Hotel Name London",
    "avg_rating":    4.2,
    "strategy":      "primary_3yr",
    "total_reviews": 850,
    "sampled_count": 20,
    "profile":       "This centrally-located hotel offers ... Key strengths include ... Guests occasionally note ..."
  }
}
```

---

## scripts/ 폴더 상세

전처리·EDA 파이프라인이 번호 순서대로 구성돼 있습니다. 자세한 내용은 **[전처리 안내](docs/preprocessing.md)** 를 참고하세요.

### 파이프라인 흐름

```
HotelRec.txt (47GB)
    │
    ├── 01_peek.py          스키마 미리보기 (콘솔 출력)
    ├── 02_validate.py      전체 검증 통계  →  reports/eda/all/validation_stats.json
    ├── 03_sample.py        랜덤 샘플링     →  data/processed/sample_{k}.jsonl
    ├── 04_filter_parquet.py  품질 필터링   →  data/processed/hotelrec_filtered.parquet
    ├── 05_eda.py           전체 EDA 차트   →  reports/eda/all/eda_*.png
    ├── 06_normalize.py     정규화 + ID 매핑 → data/processed/hotelrec_normalized.parquet
    ├── 07_kcore_filter.py  K-core 필터링   →  data/processed/hotelrec_kcore{k}.parquet
    ├── 08_make_views.py    학습/검증 분할   →  data/splits/
    ├── 09_geo_analysis.py  지역별 분포 분석 →  reports/eda/all/geo_stats.csv + geo_*.png
    │
    └── 10_extract_london.py  런던 추출     →  data/processed/london_reviews.json
            │
            ├── 11_london_eda.py   런던(46 geo) EDA  →  reports/eda/london/london_eda_*.png
            └── 12_g186338_eda.py  런던 중심부 EDA   →  reports/eda/london_core/g186338_eda_*.png
```

### 스크립트 요약

| 스크립트 | 역할 | 주요 입력 | 주요 출력 |
|---------|------|---------|---------|
| `01_peek.py` | 데이터 스키마 확인 | HotelRec.txt | 콘솔 출력 |
| `02_validate.py` | 품질 통계 수집 | HotelRec.txt | validation_stats.json |
| `03_sample.py` | 균등 랜덤 샘플링 (Reservoir) | HotelRec.txt | sample_{k}.jsonl |
| `04_filter_parquet.py` | 품질 필터 + Parquet 변환 | HotelRec.txt | hotelrec_filtered.parquet |
| `05_eda.py` | EDA 차트 4종 생성 | filtered.parquet / sample.jsonl / **원본** | eda_*.png |
| `06_normalize.py` | 정규화 + 정수 인덱싱 | HotelRec.txt | hotelrec_normalized.parquet, id_maps.pkl |
| `07_kcore_filter.py` | K-core 필터링 | normalized.parquet | hotelrec_kcore{k}.parquet |
| `08_make_views.py` | train/val/test 분할, NLP용, 메타 집계 | kcore.parquet | views/*.parquet |
| `09_geo_analysis.py` | 지역별 분포 시각화 | hotels.parquet / **원본** | geo_stats.csv, geo_*.png |
| `10_extract_london.py` | 런던 리뷰 추출 (46 geo_id) | HotelRec.txt + geo_stats.csv | london_reviews.json |
| `11_london_eda.py` | 런던 전체 EDA 차트 5종 | london_reviews.json | london_eda_*.png |
| `12_g186338_eda.py` | 런던 중심부 EDA 차트 5종 | london_reviews.json | g186338_eda_*.png |

> `05_eda.py`와 `09_geo_analysis.py`는 `--src raw` / `--raw` 플래그로 사전 처리 없이 HotelRec.txt 원본에서 직접 실행할 수 있습니다.

---

## 출력 폴더 상세

### reports/eda/all/

전체 HotelRec 데이터를 처리한 결과물입니다.

| 파일 | 설명 |
|------|------|
| `validation_stats.json` | 데이터 품질 통계 (결측값, 평점 분포, 날짜 범위 등) |
| `geo_stats.csv` | 지역별 리뷰 수·호텔 수·평균 평점 (40,771개 geo_id) |
| `eda_rating_dist.png` | 평점 분포 막대 차트 |
| `eda_text_length.png` | 텍스트 길이 히스토그램 |
| `eda_year_dist.png` | 연도별 리뷰 수 |
| `eda_sub_ratings.png` | 서브 평점 항목별 평균 |
| `geo_top30_reviews.png` | 리뷰 수 Top 30 지역 |
| `geo_top30_hotels.png` | 호텔 수 Top 30 지역 |
| `geo_rating_top20.png` | 평균 평점 Top 20 지역 |
| `data/processed/`, `data/splits/` (별도 폴더) | 중간 처리 데이터 (대용량 파일은 Git 제외, 재생성 가능) |

### reports/eda/london/

런던 전체(46개 geo_id, 836,435건) EDA 결과입니다.

| 파일 | 설명 |
|------|------|
| `data/processed/london_reviews.json` (별도 폴더) | 런던 리뷰 전체 (769 MB, Git 제외) |
| `london_eda_rating_dist.png` | 평점 분포 |
| `london_eda_text_length.png` | 텍스트 길이 히스토그램 |
| `london_eda_year_dist.png` | 연도별 리뷰 수 |
| `london_eda_sub_ratings.png` | 서브 평점 평균 |
| `london_eda_top_hotels.png` | 리뷰 수 Top 20 호텔 |

### reports/eda/london_core/

런던 중심부(geo_id g186338 단독, 728,654건, 호텔 1,618개) EDA 결과입니다.

| 파일 | 설명 |
|------|------|
| `g186338_eda_rating_dist.png` | 평점 분포 |
| `g186338_eda_text_length.png` | 텍스트 길이 히스토그램 |
| `g186338_eda_year_dist.png` | 연도별 리뷰 수 |
| `g186338_eda_sub_ratings.png` | 서브 평점 평균 |
| `g186338_eda_top_hotels.png` | 리뷰 수 Top 20 호텔 |

### 런던 범위 기준

`10_extract_london.py`는 `geo_stats.csv`에서 `location_slug`에 `"London_England"`가 포함된 geo_id를 모두 선택합니다. Greater London 행정구역(32개 자치구 + City of London) 전체가 포함되며, Heathrow 공항 인근(Hounslow, Hayes, West Drayton 등)도 포함됩니다. Windsor, Watford, Guildford 등 Greater London 경계 밖은 제외됩니다.

---

## 환경 설정

[uv](https://docs.astral.sh/uv/)로 Python 버전(`.python-version`, 3.12)과 패키지 버전(`uv.lock`)을 고정합니다.
macOS와 Windows 모두 같은 방법으로 설정합니다.

```bash
# uv 설치 (최초 1회)
curl -LsSf https://astral.sh/uv/install.sh | sh                          # macOS
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # Windows

# 프로젝트 루트에서 환경 생성 (.venv/, Python 3.12 자동 설치)
uv sync

# 실행: 가상환경 활성화 없이 uv run 사용
uv run python scripts/semantic_ids/rqvae/rqvae.py
```

패키지를 추가할 때는 `pip install` 대신 `uv add <패키지>`를 사용하고, 변경된 `pyproject.toml`과 `uv.lock`을 함께 커밋합니다.
아래 문서의 `python ...` 명령은 `uv run python ...`으로 실행하거나, `.venv`를 활성화한 뒤 실행합니다.

`scripts/profiles/generate_profiles.py` 실행 시 `.env` 파일에 API 키가 필요합니다.
`.env.example`을 `.env`로 복사한 뒤 키를 채웁니다. 키는 Git에 올리지 않습니다.

```
LUXIA_API_KEY=your_api_key_here
```

`data/raw/`의 원본 데이터는 Git에 포함되지 않으므로 팀 공유 폴더에서 받아 같은 위치에 둡니다.

---

## 빠른 실행 (사전 처리 없이 EDA만)

`HotelRec.txt`만 있으면 아래 명령으로 전체 EDA와 런던 추출까지 실행할 수 있습니다.

```bash
# 전체 데이터 EDA (약 7분)
python scripts/analysis/05_eda.py --src raw

# 지역별 분포 분석 및 geo_stats.csv 생성 (약 7분)
python scripts/analysis/09_geo_analysis.py --raw

# 런던 리뷰 추출 (약 6분)
python scripts/preprocessing/10_extract_london.py

# 런던 EDA
python scripts/analysis/11_london_eda.py
python scripts/analysis/12_g186338_eda.py
```


## Semantic ID 구현 및 다음 단계

두 방식 모두 동일한 1,619개 호텔에 대해 4토큰 고유 ID를 생성했다.
생성·분석 코드는 `scripts/`, 산출물은 `artifacts/`, 그래프는 `reports/`에 분리해 보관한다.

- [Semantic ID 실행 및 산출물](docs/semantic_ids/README.md)
- [평가 메트릭 및 BM25·SASRec·BERT4Rec 실험 계획](docs/EXPERIMENT_PLAN.md)

영어 선호 질의 6개와 리뷰 세부 평점 대리 정답을 사용한 query pilot,
동일 Sentence-T5 입력·코드 용량을 사용한 양자화기 비교 실험을 수행했다.
학습·평가 범위와 재현 명령은 [실험 코드 안내](docs/EXPERIMENTS.md)에 정리했다.


## 폴더 정리 원칙

생성·분석·평가 코드는 scripts/ 아래 용도별 폴더에 둔다. 실험 설정과 지표의 출처를 실행 기록에 남긴다.
`src` 패키지화와 공통 학습 진입점은 baseline 구현 단계에서 진행한다.
BM25 검색과 query pilot 평가를 구현했다. SASRec·BERT4Rec과 신경망 기반 질의→ID 생성 모델은 후속 과제다.

대용량 원본은 이 저장소에 들어 있지 않다. 원본은 `data/raw/`에 배치해야 하며,
상위 `hotelrec_project/`에 남아 있는 파일은 이번 정리에서 이동하지 않았다.
프로파일·ID·임베딩·체크포인트·그림은 기존 파일을 그대로 보존했다.
새 대용량 모델 파일은 Git에서 제외하고, 기존에 추적 중인 산출물은 계속 유지한다.
