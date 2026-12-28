# 콘솔 용돈 기입장

터미널(cmd)에서 수입과 지출을 기록하고, 검색하고, 월별로 요약하는 프로그램입니다.
Python 3.10 이상이면 되고, 따로 설치할 라이브러리가 없습니다(표준 라이브러리만 사용).

## 실행 방법

이 폴더에서 터미널을 열고 아래처럼 입력합니다.

```
python -m budget_app <명령> [옵션]
```

윈도우에서는 `용돈.bat` 덕분에 짧게 쓸 수 있습니다. 두 방식은 똑같이 동작합니다.

```
용돈 추가        (= python -m budget_app add)
용돈 목록        (= python -m budget_app list)
```

사용 방법은 `python -m budget_app --help`, 명령별 사용 방법은 `python -m budget_app search --help`처럼 봅니다.

## 명령

| 기능 | 명령 | 짧은 명령 |
| --- | --- | --- |
| 거래 추가 (대화형) | `add` | `용돈 추가` |
| 최신순 목록 | `list --limit 10` | `용돈 목록` |
| 검색 | `search --from 2024-01-01 --to 2024-01-31 --category food --type expense -q 점심 --tag meal` | `용돈 검색 점심` |
| 월별 요약 | `summary --month 2024-01 --top 3` | `용돈 요약` |
| 예산 설정 | `budget set --month 2024-01 --amount 500000` | `용돈 예산 설정` |
| 예산 조회 | `budget list` | `용돈 예산 목록` |
| 예산 수정 | `budget update --month 2024-01 --amount 600000` | `용돈 예산 수정` |
| 예산 삭제 | `budget remove --month 2024-01` | `용돈 예산 삭제` |
| 카테고리 추가, 목록, 삭제 | `category add`, `category list`, `category remove` | `용돈 카테고리 추가`, `목록`, `삭제` |
| 거래 수정 (대화형) | `update --id TX-000001` | `용돈 수정` |
| 거래 삭제 | `delete --id TX-000001` | `용돈 삭제` |
| CSV 내보내기 | `export --out export.csv --month 2024-01` | `용돈 내보내기` |
| CSV 가져오기 | `import --from import.csv` | `용돈 가져오기` |

보너스 기능

| 기능 | 명령 | 짧은 명령 |
| --- | --- | --- |
| 백업, 복구 | `backup`, `restore <파일>` | `용돈 백업`, `용돈 복구` |
| 반복 내역 등록, 목록, 수정, 삭제 | `recurring add`, `list`, `update`, `remove` | `용돈 반복 추가`, `목록`, `수정`, `삭제` |
| 반복 내역을 그 달의 거래로 만들기 | `recurring apply --month 2024-01` | `용돈 반복 생성` |
| 지출 그래프 | `graph --month 2024-01`, `graph day` | `용돈 그래프`, `용돈 그래프 날짜` |

### 정해 둔 동작

- **수정(update)은 대화형입니다.** 고칠 칸만 골라 다시 입력하고 `저장`을 고릅니다. id를 적지 않으면 목록에서 고릅니다.
- **삭제(delete)** 는 `--id`를 적으면 바로 지웁니다. id를 적지 않으면 목록에서 여러 건을 고르고, 지우기 전에 한 번 확인합니다.
- **카테고리 삭제**는 그 카테고리를 쓰는 거래나 반복 내역이 있으면 막습니다.
- **카테고리 파일이 비어 있으면** 기본 카테고리(food, transport, rent, salary, etc)를 자동으로 만듭니다.
- `--month`를 적지 않으면 요약, 그래프, 반복 생성은 이번 달을 씁니다. 날짜와 월에는 `now`를 쓸 수 있습니다.

### 입력할 때 쓰는 키

| 키 | 하는 일 |
| --- | --- |
| 방향키, Tab | 보기나 목록에서 옮기기 |
| Shift + 위아래 | (삭제 목록) 이어서 여러 개 고르기 |
| Ctrl + 위아래, 스페이스 | (삭제 목록) 떨어진 것을 하나씩 고르기 |
| `back` 입력 | 앞 칸으로 돌아가기 |
| `cancel` 입력 | 저장하지 않고 그만두기 |

## 저장 파일

기본 저장 폴더는 `./data`이고, `--data-dir <폴더>`로 바꿀 수 있습니다. 파일이 없으면 처음 실행할 때 자동으로 만듭니다.
형식은 한 줄에 데이터 하나씩 적는 JSONL이고, 글자는 UTF-8입니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 | `{"id": "R-001", "type": "income", "category": "salary", "amount": 3000000, "day": 25, "memo": "월급", "tags": []}` |
| `budget.log` | 실행 기록 | `2024-01-15 12:30:00 \| list \| 0.001초 \| 성공` |
| `backups/` | 백업 zip | `backup-20240115-123000.zip` |

반복 내역이 만든 거래에는 `"made_by": "R-001@2024-01"`이 더 붙습니다. 같은 달에 두 번 만들어지지 않게 하는 표시입니다.

수정과 삭제는 임시 파일에 전부 쓴 다음 한 번에 교체합니다. 도중에 꺼져도 원래 파일이 남습니다.

## CSV 형식 (import / export)

UTF-8이고 첫 줄은 칸 이름입니다.

| column | required | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,)로 구분한 문자열 |

```csv
date,type,category,amount,memo,tags
2024-01-15,expense,food,15000,점심,"meal,친구"
```

- 내보내기는 `--month`나 `--from`/`--to` 중 하나 이상이 필요합니다. 모두 비워 두면 화면에서 기간(이번 달, 지난달, 전체, 직접 입력)을 고릅니다.
- `--out`을 적지 않으면 지금 폴더에 `export-2024-01.csv`처럼 기간이 붙은 파일을 만듭니다. 같은 기간을 다시 내보내면 새 파일로 바뀝니다. 엑셀에서 한글이 깨지지 않도록 파일 맨 앞에 UTF-8 표시(BOM)를 넣습니다.
- 가져오기는 잘못된 줄만 건너뛰고 이유를 알려 줍니다.
- 가져올 파일을 적지 않으면 지금 폴더의 CSV 파일 목록에서 고릅니다. 이미 있는 내역과 똑같은 것이 있으면 뺄지 물어봅니다. `--from`으로 파일을 적으면 묻지 않고 모두 가져옵니다.

## 오류와 종료 코드

오류는 `[오류] 원인`과 `[힌트] 해결 방법`으로 보여 줍니다.
정상 종료와 사용자가 고른 취소는 0, 실행 중 오류는 1, 잘못 입력한 명령은 2로 끝납니다.

## 코드 구조

| 역할 | 파일 | 하는 일 |
| --- | --- | --- |
| CLI | `cli.py`, `commands.py`, `prompts.py` | 명령 연결, 명령별 동작, 질문하기 |
| 화면 | `menu.py`, `picker.py`, `formatter.py`, `graph.py` | 방향키 메뉴, 목록에서 고르기, 표, 그래프 |
| 서비스 | `service.py` | 검색, 요약, 카테고리 확인 같은 규칙 |
| 저장소 | `storage.py`, `csv_io.py`, `backup.py` | 파일 읽고 쓰기 |
| 모델 | `models.py` | 거래 한 건의 모양과 입력 검사 |
| 공통 | `decorators.py`, `errors.py` | 오류 안내, 실행 기록 |

- **제너레이터:** `storage.py`의 `JsonlFile.read`, `service.py`의 `stream_matching`
- **데코레이터:** `decorators.py`의 `handle_errors`, `record_run`

## 테스트

```
python -m unittest discover tests
```
