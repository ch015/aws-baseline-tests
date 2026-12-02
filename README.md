# aws-baseline-tests

> **상태: v0.3.** 자기 Terraform/OpenTofu 코드와 자기 AWS 계정을 CIS AWS Foundations Benchmark 7.0.0 기준으로 점검하는 CLI(`abt scan`)와, 그 점검이 계정 없이 어디까지 재현 가능하게 검증되는지 재는 연구용 벤치마크를 함께 담고 있습니다. **실제 AWS 계정에서는 검증하지 않았습니다.** 계정 점검은 로컬 에뮬레이터(Moto, Floci)로만, IaC 점검은 공개 Terraform 모듈 예제로 끝까지 실행해 확인했습니다(아래 "실사용 검증"). 설계 전체는 [DESIGN.md](DESIGN.md), 변경 내역은 [CHANGELOG.md](CHANGELOG.md)에 있습니다.

*Check your Terraform/OpenTofu code and AWS account against the CIS AWS Foundations Benchmark (read-only), and measure how much of it can be verified without an AWS account.*

## 내 데이터로 5분 안에 써 보기

요구 사항: macOS 또는 Linux(amd64·arm64), Python 3.12 또는 3.13, [uv](https://docs.astral.sh/uv/), git, 네트워크(설치와 OPA·OpenTofu 내려받기, 디렉터리 점검 때 provider 내려받기). 디스크: OPA·OpenTofu 약 170 MB, 디렉터리 점검을 한 번 하면 AWS provider 캐시가 약 0.75 GB 생깁니다(provider 버전·플랫폼마다 늘어남, `~/.cache/abt/work/scan`). `abt cache info`로 크기를 보고 `abt cache clean`으로 지웁니다(`--tools`를 붙이면 OPA·OpenTofu도).

```sh
# 1. 설치. --constraints는 간접 의존성(botocore 등)까지 uv.lock과 같은 버전으로 고정합니다
#    (pipx: pipx install --python python3.12 --pip-args="-c <같은 URL>" git+https://github.com/ch015/aws-baseline-tests)
uv tool install --constraints https://raw.githubusercontent.com/ch015/aws-baseline-tests/main/constraints.txt \
  git+https://github.com/ch015/aws-baseline-tests
abt tools fetch --with-tofu     # OPA v1.23.0, OpenTofu v1.13.10 (SHA-256 검증, ~/.cache/abt/tools)

# 2. Terraform/OpenTofu 코드 점검: 루트 모듈 디렉터리를 그대로 줍니다
abt scan iac ./infra --out abt-report

# 3. AWS 계정 점검 (읽기 전용): 먼저 최소 권한 정책을 확인하고, 계정 ID를 보고 확인한 뒤 시작합니다
abt scan account --print-iam-policy            # 이 정책(또는 AWS 관리형 SecurityAudit)을 가진 자격 증명이면 됩니다
abt scan account --profile audit --region ap-northeast-2 --out abt-report
```

`abt-report/`에 `report.md`, `report.html`(단일 파일), `findings.json`, `findings.sarif`가 생기고, 화면에는 Markdown 보고서가 나옵니다. 실패 항목마다 이유, 해당 리소스(IaC는 `파일:줄`), 왜 문제인지, 고치는 방법, AWS 문서 링크가 붙습니다.

**`abt scan iac`가 받는 입력**
- `*.tf` 또는 `*.tf.json`(JSON 문법)이 있는 디렉터리: 임시 사본에서 `tofu init`과 `tofu plan`을 돌립니다. 로컬 모듈(`source = "../modules/x"`)도 함께 복사하고 원본 디렉터리에는 아무것도 쓰지 않습니다. aws provider 블록은 가짜 자격 증명과 일회용 로컬 Moto 서버로 덮어쓰고, provider의 AWS 요청은 abt의 egress gate(HTTP 프록시)를 지나 그 Moto 서버로만 갑니다. 내 자격 증명·프로필은 전달되지 않습니다. 변수는 `--var-file`, `--var`로 줍니다.
  - **점검 대상 코드가 실행됩니다.** `tofu init`은 코드가 지정한 provider와 모듈을 레지스트리·git·https 출처에서 직접 내려받고(gate를 거치지 않음), `tofu plan`은 provider 바이너리를 내 사용자 권한으로 실행합니다. gate는 프록시 설정을 따르는 HTTP 요청만 막을 수 있습니다. 그래서 abt는 plan 전에 다음을 찾으면 멈춥니다(종료 코드 2): 프로그램을 실행하는 `data "external"`, 저장소 서비스에서 받는 모듈 출처(`s3::`, `gcs::`, amazonaws.com·googleapis.com URL), 그리고 init 뒤 잠금 파일에 짧은 목록(hashicorp의 aws, random, null, time, local, cloudinit) 밖의 provider가 있는 경우. 레지스트리 모듈 안에서 끌려오는 provider도 잠금 파일에서 잡힙니다. 믿는 코드라면 `--trust-code`로 이 검사를 건너뜁니다.
  - **믿을 수 있는 코드만 디렉터리로 점검하세요**(직접 `terraform plan`을 돌려도 되는 코드). 남의 저장소는 믿을 수 있는 곳에서 만든 plan JSON을 주는 편이 안전합니다. 레지스트리 모듈 안의 모듈 출처는 init 전에 볼 수 없어서 검사하지 못합니다.
- plan JSON: 실제 계정 상태를 반영한 plan을 보고 싶으면 직접 만든 plan을 주세요. `terraform plan -out tf.plan && terraform show -json tf.plan > plan.json`, 그다음 `abt scan iac plan.json`. 바이너리 plan 파일을 주면 변환 명령을 알려 줍니다.
- state JSON(`terraform show -json`, plan 없이): 이미 만든 리소스를 값으로 점검합니다(설정 참조 정보는 없음).

디렉터리 점검의 plan은 **빈 계정을 가정**합니다. 실제 계정에서만 정해지는 값(기존 리소스 ID, 원격 state)은 "apply 후에야 아는 값"이 되고, 그런 값에 판정이 걸리면 `undetermined`(미정)로 둡니다. 미정 항목은 보고서의 "Check by hand"에 리소스와 함께 모이고 종료 코드 3이 됩니다. `n/a`는 판정할 리소스가 없다는 뜻입니다. 데이터 소스가 Moto에 없는 API를 부르면 plan이 실패하고 종료 코드 2로 끝납니다(예: `terraform-aws-vpc` complete 예제의 `aws_vpc_endpoint_service`). 그럴 때는 plan JSON을 직접 만들어 주세요.

**`abt scan account`의 안전장치**: 모든 boto3 클라이언트가 호출 직전에 (서비스, 연산)을 읽기 전용 허용 목록([src/abt/readonly.py](src/abt/readonly.py))과 대조하고, 목록에 없으면 서명·전송 전에 멈춥니다. 목록에는 Get/List/Describe/Head 연산과 `iam:GenerateCredentialReport`(자격 증명 보고서 생성 요청. 설정을 바꾸지 않음)만 있습니다. 최소 권한 정책 [docs/iam-policy.json](docs/iam-policy.json)은 같은 목록에서 만들어집니다. 시작 전에 계정 ID, 주체 ARN, 리전을 보여 주고 묻습니다. CI에서는 `--yes`를 붙입니다. 리전은 `--region`을 여러 번 주거나 `--all-regions`로 정합니다. 자격 증명은 boto3 기본 체인(프로필, 환경 변수, SSO)이 찾고 abt는 저장하지 않습니다.

**종료 코드**

| 코드 | 뜻 |
|---|---|
| 0 | 실패한 항목 없음, 모든 항목이 판정됨(`pass` 또는 판정 대상 없음 `n/a`) |
| 1 | 실패한 항목이 하나 이상 |
| 2 | abt가 실행되지 못함(입력 오류, 자격 증명, 도구 없음, plan 실패, 예상 밖 오류). 한 줄 오류만 내고 traceback은 `ABT_DEBUG=1`일 때만 보입니다 |
| 3 | 실패는 없지만 판정하지 못한 항목이 있음: `error`(예: 권한 부족 `AccessDenied`) 또는 `undetermined`(apply 후에야 아는 값) |

리소스가 하나도 없는 plan은 경고를 내고 모든 항목이 `n/a`가 됩니다. CI에서 빈 plan을 통과로 보지 않으려면 `--fail-on-empty`(종료 코드 2)를 붙이세요.

**GitHub Actions에서 쓰기** (SARIF를 code scanning에 올리는 예. action은 커밋 SHA로 고정하세요)

```yaml
- run: |
    uv tool install --constraints https://raw.githubusercontent.com/ch015/aws-baseline-tests/main/constraints.txt git+https://github.com/ch015/aws-baseline-tests
    abt tools fetch --with-tofu
    abt scan iac infra --out abt-report --stdout none --fail-on-empty || test $? -eq 1   # 1(실패 있음)만 다음 단계로
- uses: github/codeql-action/upload-sarif@<commit-sha>
  with:
    sarif_file: abt-report/findings.sarif
```

SARIF의 파일 경로는 점검한 디렉터리를 담은 git 작업 트리의 루트 기준입니다(git 밖이면 현재 디렉터리 기준, `--sarif-root`로 바꿀 수 있음). 그래서 code scanning이 파일과 줄을 찾습니다. Markdown·HTML의 `파일:줄`은 점검한 디렉터리 기준입니다.

`abt scan list-checks`로 점검 항목을, `abt scan iac --help`, `abt scan account --help`로 모든 옵션을 볼 수 있습니다. 출력의 항목 요약은 이 프로젝트가 직접 쓴 문장이고 CIS 본문이 아닙니다.

### 점검 항목

IaC 23개, 계정 33개(CIS AWS Foundations 7.0.0 항목 번호). 판정 조건은 각 [카탈로그 항목](specs/cis/v7.0.0/)의 `condition`에 있습니다.

| 영역 | IaC (`scan iac`) | 계정 (`scan account`) |
|---|---|---|
| IAM | 2.8·2.9 암호 정책, 2.13 사용자 직접 정책, 2.14 `*:*` 정책, 2.16 인스턴스 프로파일 | 같은 항목 + 2.4 root 액세스 키, 2.5 root MFA, 2.10 콘솔 사용자 MFA, 2.11 45일 미사용 자격 증명, 2.12 90일 키 교체(자격 증명 보고서), 2.15 Support 역할, 2.17 만료 서버 인증서, 2.18 Access Analyzer |
| S3·RDS·EFS | 3.1.1 TLS 강제, 3.1.4 퍼블릭 액세스 차단, 3.2.1–3.2.3 RDS 암호화·마이너 업그레이드·공개 여부, 3.3.1 EFS 암호화 | 같은 항목 |
| 로깅 | 4.1 다중 리전 트레일, 4.2 로그 파일 검증, 4.3 Config 기록, 4.5 KMS 암호화, 4.6 KMS 키 회전, 4.7 VPC 흐름 로그 | 같은 항목 + 4.4 트레일 버킷 접근 로깅, 5.16 Security Hub |
| 네트워크 | 6.1.1 EBS 기본 암호화, 6.2 NACL 22·3389, 6.3·6.4 보안 그룹 0.0.0.0/0·::/0의 22·3389, 6.5 기본 보안 그룹, 6.7 IMDSv2 | 같은 항목 |

점검하지 않는 항목: 메트릭 필터·경보(5.1–5.15), Organizations(2.1.x), 연락처(2.2, 2.3), 수동 판단 항목(2.6, 2.7, 2.19 등), MFA Delete(3.1.2), Macie(3.1.3), 다중 AZ(3.2.4), 접근 로깅 전반(4.10), CIFS(6.1.2), 피어링 라우팅(6.6). `abt scan list-checks`에 없는 항목은 결과에 나오지 않습니다.

### 큰 입력 처리 (이 기기에서 실측, macOS arm64)

| 입력 | 크기 | 전체 시간 | 최대 메모리 |
|---|---|---|---|
| `terraform-aws-ec2-instance` complete 예제의 plan JSON | 리소스 103개 | 3.3초 | 57 MB |
| 같은 plan을 10배로 늘린 것(`scripts/scale-plan.py`, 실제 plan을 child module로 복제) | 1,030개, 9.8 MiB | 4.1초 | 189 MB |
| 50배 | 5,150개, 48.7 MiB | 10.7초 | 0.84 GB |
| 100배 | 10,300개, 97.4 MiB | 19.0초 | 1.53 GB |
| 디렉터리 점검(plan 포함) 공개 예제 14개 | 예제당 리소스 1–103개 | 예제당 18–34초(대부분 `tofu init`·`plan`) | |
| 계정 점검, Moto에 사용자 200·역할 100·보안 그룹 300·버킷 100·KMS 키 50 (`scripts/account-scale.py`) | 33개 항목, 1개 리전 | 25.8초(그중 17초는 Moto에 없는 Access Analyzer API의 재시도) | |

JSON 입력은 기본 1 GiB까지 받습니다(`--max-input-mb`). 늘린 plan에서도 항목별 판정은 원본과 같았습니다. 에뮬레이터 시간은 실제 AWS API 지연이나 throttling을 반영하지 않습니다. 실제 계정의 시간은 재지 않았습니다.

## 실사용 검증

"검증됨"은 실제 공개 데이터나 로컬의 실제 환경으로 끝까지 돌려 결과를 확인한 것만 뜻합니다. 대상·버전·명령·출력은 [docs/verification.md](docs/verification.md)에 있습니다.

| 대상 | 무엇으로 | 결과 |
|---|---|---|
| `abt scan iac`, 디렉터리 입력 | terraform-aws-modules 7개 저장소의 예제 14개(태그·커밋 고정, [experiments/v0.3-public-modules.yaml](experiments/v0.3-public-modules.yaml)), `scripts/scan-public-modules.py` | 13개 plan·판정 완료(리소스 합 511개), 1개는 Moto에 없는 데이터 소스 API로 plan 실패(종료 코드 2). 실패 판정을 원본 코드와 대조해 모두 실제 설정과 일치함을 확인(예: `iam-account` 예제의 `minimum_password_length = 6`, `ec2-instance` 예제의 인스턴스 역할에 `AdministratorAccess`, `kms` 예제의 `enable_key_rotation = false`) |
| `abt scan account` | 데모 계정([examples/account-demo](examples/account-demo/), IAM·KMS·S3·CloudTrail·Config·VPC·EC2·EFS)을 로컬 에뮬레이터에 apply하고 같은 읽기 전용 경로로 점검, `abt verify account` | Floci 2.5.0: apply 성공(리소스 36개), **33/33 항목이 기대 판정과 같음**(2.14는 기대대로 `fail`이지만 근거에 `OnlyAttached` 편차로 보이는 `AWSMcpServiceActionsFullAccess`가 섞여 있음). Moto 5.2.6(PyPI·이미지 두 형태 모두): 28/33. 차이 5개는 에뮬레이터 쪽 원인입니다. Moto에 Access Analyzer가 없어 2.18이 `error`, OpenTofu provider의 `CreateTrail` 요청에 Moto가 404를 돌려 트레일이 만들어지지 않아 4.1·4.2·4.4·4.5가 기대와 달랐습니다(같은 요청을 boto3로 보내면 Moto가 받음). 세 실행 모두 egress gate 거부 0건, 컨테이너 외부 상대 0건. 결과: [releases/v0.3.0/account-verify/](releases/v0.3.0/account-verify/) |
| 설치 | 새 clone에서 `uv tool install <clone 경로>` 후 저장소 밖 디렉터리에서 실행 | [docs/verification.md](docs/verification.md) §4 (새 clone 실물 검증) |
| **실제 AWS 계정** | — | **검증 안 함.** 이 프로젝트는 실제 계정에 요청을 보내지 않습니다. 실제 계정에서의 동작(API 지연, 권한 경계, 조직 정책, 다른 리전 동작)은 확인되지 않았습니다 |

## 안 되는 것 (v0.3)

- **실제 AWS 계정에서 검증하지 않았습니다.** 계정 점검의 판정 로직은 에뮬레이터 응답으로만 확인했고, 에뮬레이터와 AWS의 응답 차이(예: Moto의 자격 증명 보고서에 root 행이 없음, Floci의 `ListPolicies(OnlyAttached)` 필터 무시)는 실제 계정에서는 다르게 나타날 수 있습니다.
- 계정 점검은 계정 하나씩입니다. Organizations 전체, 위임 관리자, 다른 계정으로 역할 전환(assume role 체인)은 boto3 프로필 설정으로만 가능하고 abt가 따로 지원하지 않습니다.
- **디렉터리 점검은 점검 대상 코드를 실행합니다**(`tofu init`·`tofu plan`). abt는 plan 전에 `data "external"`, 저장소 서비스 모듈 출처, 짧은 목록 밖의 provider를 막지만 격리가 아닙니다. 레지스트리 모듈 안에 들어 있는 모듈 출처(init 중에 내려받음)와 목록 안 provider 자체의 동작은 검사하지 않습니다. 믿을 수 없는 코드는 plan JSON으로 주세요.
- 디렉터리 점검은 빈 계정 기준 plan입니다. 원격 state, 기존 리소스를 읽는 데이터 소스, `local` 값을 거친 참조는 판정하지 못하고 `undetermined`(미정)로 둡니다(예: `terraform-aws-vpc` flow-log 예제의 4.7). 변수 값이 `null`이어서 생략과 같은 속성도 "설정식이 있음"으로 보고 미정으로 둡니다(예: `iam-account` 예제의 2.9).
- 6.2(NACL)는 0.0.0.0/0·::/0과 정확히 같은 CIDR의 항목만 순서대로 봅니다. 여러 좁은 deny로 인터넷 전체를 막은 경우(예: 0.0.0.0/1과 128.0.0.0/1)는 열린 것으로 판정합니다. IaC에서 한 ACL에 인라인 ingress와 독립 `aws_network_acl_rule`을 섞으면 서로 다른 ACL로 봅니다.
- 계정 점검의 CloudTrail 항목은 `--region`으로 준 리전에서 보이는 트레일만 봅니다. 점검하지 않은 리전의 단일 리전 트레일은 보이지 않습니다(보고서의 이유에 본 리전을 적음).
- Moto가 구현하지 않은 API를 부르는 데이터 소스가 있으면 디렉터리 점검이 실패합니다. Terraform 바이너리(`--tofu terraform`)로의 plan은 시험하지 않았습니다. CloudFormation, Pulumi, CDK 입력은 받지 않습니다.
- 메트릭 필터·경보(5.x), MFA Delete 등 위 표 밖의 항목은 점검하지 않습니다. 2.14와 3.1.1은 Condition·NotAction·Resource 범위를 해석하지 않습니다(카탈로그 `partial`).
- 2.11·2.12처럼 시간에 따라 바뀌는 항목은 고정 시각을 넣은 단위 테스트로만 확인했습니다. 에뮬레이터는 생성·사용 시각을 바꿀 수 없습니다.
- 컨테이너 이미지로 abt를 배포하지 않습니다(`uv tool install`/`pipx`만).
- 수동 CI job(`runtime.yml`, `verify.yml`)은 GitHub에서 아직 돌지 않았습니다.
- 연구 쪽 미구현: 백엔드 A(LocalStack 4.14.0)와 소스 빌드 이미지(이미지 이용 조건이 확인되지 않아 보류, DESIGN §4.4-3), Prowler·Trivy·Security Hub 비교(v0.4로 이동), drift, 2인 분류 검토와 κ, CIS PDF 원문 대조, 사람의 편차 판정(양식만 있음).
- LLM을 쓰는 기능은 없습니다. 판정은 모두 결정론적인 정책과 코드가 냅니다. API 키도 필요 없습니다.

## 연구·벤치마크

여기부터는 점검 도구 자체가 계정 없이 얼마나 재현 가능하게 검증되는지 재는 연구 부분입니다. 합성 fixture와 로컬 에뮬레이터만 씁니다.

### 연구 실행 빠른 시작 (clone 필요)

요구 사항
- macOS 또는 Linux, amd64·arm64
- Python 3.12 또는 3.13 (`.python-version`은 3.12)
- [uv](https://docs.astral.sh/uv/) (0.12.19에서 확인. 더 낮은 버전은 시험하지 않음)
- 네트워크는 설치 단계(PyPI, OPA 내려받기)에만 필요합니다. 테스트와 샘플 실행은 오프라인으로 동작합니다.
- 런타임(v0.2, 선택): 위에 더해 OpenTofu와 AWS provider를 한 번 내려받습니다(해시 검증). Docker 백엔드를 쓰려면 Docker 데몬(예: Rancher Desktop, Docker Desktop)이 필요합니다.

```sh
git clone https://github.com/ch015/aws-baseline-tests.git
cd aws-baseline-tests
uv sync --frozen                                 # uv.lock에 고정된 Python 의존성
uv run abt tools fetch                           # OPA v1.23.0 (SHA-256 검증 후 .tools/에 저장)
uv run pytest                                    # 전체 테스트 (로컬 fixture만 사용)
uv run abt run experiments/v0.1-static.yaml      # 샘플 실행 → results/<run_id>/
```

`make setup`, `make test`, `make sample`은 위 명령을 그대로 감싼 것입니다. `uv run pytest`는 Moto를 in-process 서버(루프백)로 띄워 런타임 검사와 안전장치 테스트도 돌립니다. OpenTofu나 Docker가 필요한 테스트는 준비되지 않았으면 건너뜁니다(skip 사유가 출력됩니다).

#### 에뮬레이터 런타임 (v0.2)

```sh
uv run abt tools fetch --with-tofu                 # OpenTofu v1.13.10 (SHA-256 검증)
uv run abt runtime prepare                         # AWS provider 6.74.0을 .work/plugin-cache에 (lock 해시 검증)
uv run pytest -m "tofu or docker"                  # apply까지 하는 테스트 (Docker 없으면 docker 테스트는 skip)
uv run abt runtime run experiments/v0.2-runtime.yaml --backend B-moto-pypi   # Docker 없이, 53개 fixture, 약 6분
```

Docker 백엔드(`B-moto-docker`: Moto 이미지, `C-floci-docker`: Floci 이미지, 둘 다 digest로 실행)까지 돌리려면 `uv run abt runtime prepare --with-docker`로 이미지를 받은 뒤 `--backend` 없이 실행합니다(세 백엔드 동시 실행. 이 기기에서 커밋 `918f2fe` 때 약 21분이었고, 지금 커밋에서는 다시 재지 않았습니다). Docker CLI는 `PATH`의 `docker`를 쓰고, 다른 경로면 `ABT_DOCKER`(예: `~/.rd/bin/docker`)와 `DOCKER_HOST`를 지정합니다. `make runtime-setup`, `make runtime`이 같은 일을 합니다. Docker를 다른 작업과 나눠 쓰는 기기에서는 컨테이너를 하나씩 띄우는 표본을 쓸 수 있습니다: `uv run abt runtime run experiments/v0.2-runtime-docker-sample.yaml --backend B-moto-docker`(46개, 약 15분), `uv run abt runtime run experiments/v0.2-runtime-floci-sample.yaml`(28개, 약 18–23분).

실행은 다음 순서입니다. 백엔드를 루프백에 띄우고, fixture마다 상태를 reset·seed한 뒤 고정된 OpenTofu로 apply하고, boto3로 계정 상태를 읽어 11개 항목을 판정합니다. 결과는 같은 fixture의 정적 판정, 검토된 정답과 비교합니다. `results/<run_id>/`에 `report.md`, `scores.json`, `verdicts.jsonl`, `deviations.json`이 남고, 실행 시간은 `timing.md`/`timing.json`(결정성 비교 대상 아님), 입력 전체는 `manifest.json`에 남습니다. 같은 입력으로 다시 돌리면 앞의 네 파일이 바이트 단위로 같아야 하며, 다르면 덮어쓰지 않고 실패합니다. 실행이 중간에 끊기면(시간 상한, 컨테이너 reset 실패 등) 끝난 fixture는 남기고 나머지는 `error`로 적은 뒤 보고서 첫머리에 **INCOMPLETE RUN**을 표시하고 종료 코드 2로 끝냅니다. v0.3부터 끝난 fixture는 `.work/runtime-checkpoints/<run_id>/`에 저장되고, 같은 명령에 `--resume`을 붙이면 나머지만 다시 돕니다. `--time-cap 0`은 상한을 없앱니다.

**실제 AWS로 요청이 나가지 않게 하는 장치**(모두 테스트가 있음): 에뮬레이터 endpoint는 `http://<루프백>:<포트>`만 허용합니다. OpenTofu와 boto3의 유일한 프록시는 로컬 egress gate이고, gate는 에뮬레이터 주소만 전달하고 나머지(모든 TLS 터널 포함)는 거부·기록합니다. boto3 클라이언트는 가짜 자격 증명, 설정 파일 무시, 루프백이 아닌 URL을 거부하는 훅을 갖습니다. apply 전에 fixture의 모든 리소스 타입에 endpoint override가 있는지 확인합니다. 컨테이너는 digest로만, `127.0.0.1`에만 게시하고, Docker 소켓과 볼륨을 마운트하지 않습니다. 컨테이너 자신의 외부 연결은 막지 않고 fixture마다 컨테이너의 소켓 표(`/proc/net`)를 읽어 루프백·사설 범위 밖 상대가 있는지 기록합니다. 표본이라 이미 끝난 짧은 UDP 교환은 보지 못합니다. 개발 중 사고 1건(가드 테스트가 가짜 키로 서명한 STS 요청 1건을 실제 endpoint로 보냄)과 그 수정은 [DESIGN.md §11](DESIGN.md#11-윤리와-안전)에 적었습니다.

런타임 실행 결과(2026-11-30, 커밋 `d041efd`, 이 기기에서 컨테이너를 한 번에 하나씩). 세 실행의 결과 파일은 [releases/v0.2.0/](releases/v0.2.0/)에 있습니다:

| 실행 (run_id) | fixture | 시간 | Deploy Success | \|Q_v,b\| | VC ours-runtime | VC ours-static (같은 fixture) | macro VDR / FPR (runtime) | 배포 조건부 VC |
|---|---|---|---|---|---|---|---|---|
| `B-moto-pypi` (`v0.2-runtime-18fdb06c4cae`) | 53 (전체) | 6분 8초, 작업자 4 | 0.89 (47/53) | 11 | 0.82 (9/11) | 0.91 (10/11) | 0.87 / 0.00 | 1.00 (8/8) |
| `B-moto-docker` (`v0.2-runtime-docker-sample-ed14c969ace9`) | 46 (표본) | 14분 47초, 작업자 1 | 0.96 (44/46) | 11 | 1.00 (8/8) | 0.88 (7/8) | 1.00 / 0.00 | 1.00 (7/7) |
| `C-floci-docker` (`v0.2-runtime-floci-sample-13500c53e4fb`) | 28 (표본) | 18분 6초, 작업자 1 | 0.96 (27/28) | 11 | 0.75 (3/4) | 0.75 (3/4) | 0.92 / 0.00 | 0.67 (2/3) |

- 런타임 도구는 Q_v,b(그 백엔드에서 Attribute Support가 1인 항목, DESIGN §6.2)로만 채점합니다. Attribute Support는 응답에 속성 키가 실제로 있을 때만 지원으로 셉니다. 세 실행 모두 11개 항목이 1이었습니다.
- VC의 분모는 Q_v입니다. Q_v는 실행한 fixture로 항목별 최소 수량(위반 3, 준수 2)을 채운 항목이라, 표본에서는 작습니다(Moto 표본 8개, Floci 표본 4개). **표본끼리나 표본과 전체 실행의 VC는 비교하지 마세요.** Floci 표본에서는 2.14가 Q_v 밖이어서, 2.14 오탐은 FPR에 나타나지 않고 아래 agreement와 편차에만 나타납니다.
- 주 지표에서 apply 실패는 `error`로 분모에 남습니다. 배포 조건부 VC는 apply에 성공한 fixture만으로 같은 계산을 한 보조 지표입니다. Moto 전체 실행의 VC 0.82는 RDS apply 실패 5건과 fixture 한계 1건 때문이고, 배포된 fixture만 보면 검사 판정은 모두 정답과 같았습니다(다만 Q_v가 8개로 줄어듭니다).
- 백엔드 간 agreement(Moto 대 Floci)는 두 백엔드를 한 실행에서 돌려야 나옵니다. v0.2에서는 30분 상한과 Docker 공유 규칙 때문에 하지 못했고, v0.3에서 전체 53개로 냈습니다(아래 "v0.3 연구 실행").

| 지표 | 값 |
|---|---|
| Static–Runtime agreement | Moto PyPI 1.00 (91/91), κ 1.0 / Moto 이미지 1.00 (82/82), κ 1.0 / Floci 0.89 (40/45), κ 0.76. 둘 다 pass/fail을 낸 쌍만 셉니다 |
| egress gate 거부 | 세 실행 모두 0건 |
| 컨테이너 소켓 표본 | Moto 이미지 46회, Floci 28회. 루프백·사설 범위 밖 상대 0건 |
| 편차(런타임 ≠ 정답) | Moto PyPI 16건(전부 apply 실패), Moto 이미지 4건(전부 apply 실패), Floci 6건 (`deviations.json`) |
| 실행 시간 추정 | fixture당 평균 Moto PyPI 25.5초, Moto 이미지 19.2초, Floci 38.7초. 350개면 직렬로 Moto 약 2.5시간, Floci 약 3.8시간 (`timing.md`) |

관찰한 원인(사람 판정 전. 판정 절차는 [docs/adjudication.md](docs/adjudication.md)):
- **Moto, RDS fixture 5개 apply 실패**: DB 인스턴스가 2개 이상이면 실패합니다. Moto 5.2.6은 모든 DB 인스턴스에 같은 `DbiResourceId`를 줍니다(`moto/rds/models.py`의 상수). provider는 이 ID로 인스턴스를 다시 읽으므로 하나로 특정하지 못합니다. AWS에서는 인스턴스마다 값이 다르고, Floci에서는 같은 fixture가 모두 apply됩니다. 에뮬레이터 편차 후보입니다.
- **Floci, 2.14가 모든 fixture에서 `fail`**: Floci 2.5.0의 `ListPolicies(OnlyAttached=True)`는 필터를 무시하고, 연결되지 않은 AWS 관리형 정책까지 돌려줍니다. 그래서 IAM 자원이 없는 fixture에서도 `AdministratorAccess`와 `AWSMcpServiceActionsFullAccess`가 "연결됨"으로 보입니다. 준수 fixture에서는 오탐(표본에서 3건)이 되고, 위반 fixture의 `fail`은 우연히 맞은 것입니다. `AWSMcpServiceActionsFullAccess`의 문서는 AWS 관리형 정책 참조(v3, 2026-11-30 확인)와 같습니다. `Allow`, `Action *`, `Resource *`에 `aws:IsMcpServiceAction` 조건이 붙어 있습니다. 정적·런타임 검사는 둘 다 Condition을 보지 않으므로 이것도 full admin으로 셉니다(카탈로그 `partial`). 따라서 정책 문서 쪽은 편차가 아니고, 편차는 OnlyAttached 필터입니다. 우회 코드는 넣지 않았습니다(편차가 결과에 드러나게 하려고).
- **Floci, `s3/m-pab-dropped` 3.1.4가 `pass`**: Floci는 퍼블릭 액세스 차단 설정이 없는 새 버킷에도 네 설정이 모두 켜진 값을 돌려줍니다. Moto는 "설정 없음"을 돌려줍니다. AWS는 2023년 4월부터 새 버킷에 퍼블릭 액세스 차단을 자동으로 켠다고 공지했습니다(AWS What's New, 2022-12-13). 다만 `GetPublicAccessBlock`이 이때 무엇을 돌려주는지는 문서에서 확인하지 못했습니다 ⚠️. Floci가 AWS에 더 가깝다면 이 fixture의 정답(`fail`)은 런타임 기준으로 틀린 것입니다. **사람이 판정할 항목**입니다.
- **Floci, `rds/m-public-aurora-default-subnet` 3.2.3이 `pass`**: 정적 정책은 CreateDBInstance 문서의 기본값 규칙으로 `fail`(공개)이라고 판정합니다. Floci는 비공개로 만듭니다. 편차 후보입니다.
- **모든 백엔드, `ec2_instance/equiv-profile-name` apply 실패**: fixture가 바깥에 이미 있다고 가정한 인스턴스 프로파일(`abt-existing-profile`)을 씁니다. 빈 계정이라 실제 AWS에서도 실패할 구성입니다. 정적 전용 fixture라는 한계입니다. 오류 형태는 다릅니다(Moto는 IAM `NoSuchEntity` 404, Floci는 AWS와 같은 `InvalidParameterValue` 400).
- 정적으로 판정하지 못한 EFS `encrypted` 생략(3.3.1)은 두 에뮬레이터 모두 암호화되지 않은 파일 시스템을 만들어 `fail`이 나왔습니다. provider가 값을 보내지 않으므로 이것은 **두 에뮬레이터의 기본값**이고, AWS 동작의 근거가 아닙니다.

**결정성(v0.2)**: 같은 커밋을 저장소와 새 clone에서 따로 실행해 비교 대상 4개 파일이 바이트 단위로 같은지 봅니다. 이번 커밋의 결과는 아래 "실물 검증"에 적었습니다. 이전 확인 경과는 [DESIGN.md §13](DESIGN.md#13-로드맵)에 있습니다. 세 백엔드를 동시에 돌린 실행의 결정성은 지금 커밋에서 확인하지 않았습니다.

**v0.2 실물 검증**(2026-11-30, 커밋 `aa28bdd`를 새 clone에 받아 위 명령을 그대로 실행, 컨테이너는 한 번에 하나): `pytest` 195 passed, 4 skipped(OpenTofu를 받기 전 2건, Checkov extra, 빈 매개변수 집합), `pytest -m "tofu or docker"` 4 passed, v0.1 샘플 정상. 런타임 세 실행(`B-moto-pypi` 351초, Moto 이미지 표본 716초, Floci 표본 674초)이 [releases/v0.2.0/](releases/v0.2.0/)과 같은 run_id를 냈고, 비교 대상 4개 파일 12개가 모두 바이트 단위로 같았습니다. 수동 CI job과 같은 절차(`B-moto-pypi` 두 번 실행 후 `cmp`)도 4개 파일이 같았습니다. egress gate 거부 0건, 컨테이너 소켓 표본(Moto 46회, Floci 28회)에서 외부 상대 0건, 끝난 뒤 남은 컨테이너 0개, `gitleaks detect` 깨끗(58개 커밋).

이 수치는 예비 결과입니다. 일치는 에뮬레이터끼리의 일치이고 AWS와의 일치를 뜻하지 않습니다(DESIGN §6.3). 편차는 아직 아무도 판정하지 않았습니다.

샘플 실행은 `results/<run_id>/`에 `report.md`, `scores.json`, `verdicts.jsonl`, `manifest.json`을 남깁니다. `run_id`는 결과를 바꿀 수 있는 입력 전체의 해시입니다: 실험 파일, 카탈로그, 스키마, 정답(`expected.yaml`), fixture plan 잠금, 정책, 도구 대응표, `abt` 코드, Python 버전, 실제로 실행한 OPA 바이너리의 SHA-256과 버전, (사용 시) Checkov 버전. 목록과 값은 `manifest.json`의 `inputs`에 남습니다. OPA 바이너리는 사용할 때마다 `tools.lock.json`과 대조합니다. 같은 입력이면 `report.md`, `scores.json`, `verdicts.jsonl`이 바이트 단위로 같습니다. 같은 `run_id` 디렉터리가 이미 있는데 내용이 다르면 덮어쓰지 않고 실패합니다. `manifest.json`만 시각과 git 상태 때문에 달라집니다.

샘플 출력 일부(2026-11-29, Checkov 포함 실행, 설계 구현 검토 반영 후, 당시 52개 fixture). 그 뒤 3.1.1 변이체 `s3/m-tls-principal-scoped`를 더해 53개가 됐습니다. Checkov 없는 실행(`v0.1-static-b37082b79566`)에서 ours-static과 B0의 VC와 macro 값은 아래와 같았습니다. Checkov는 3.1.1에 대응 검사가 없지만, Checkov 포함 실행은 다시 하지 않았습니다. 도구마다 대응 검사가 있는 항목만 채점합니다. 대응 검사가 없는 항목은 실패로 세지 않고 `not covered`로 따로 적습니다.

| tool | \|Q_v\| | not covered | VC | macro VDR [bootstrap 95%] | macro FPR |
|---|---|---|---|---|---|
| ours-static | 11 | 0 | 0.91 (10/11) [0.62, 0.98] | 0.97 [0.91, 1.00] | 0.00 |
| b0-always-fail | 11 | 0 | 0.00 (0/11) [0.00, 0.26] | 1.00 [1.00, 1.00] | 1.00 |
| b0-always-pass | 11 | 0 | 0.00 (0/11) [0.00, 0.26] | 0.00 [0.00, 0.00] | 0.00 |
| b1-checkov-narrow | 9 | 2 (2.16, 3.1.1) | 0.56 (5/9) [0.27, 0.81] | 0.87 [0.77, 0.96] | 0.00 |
| b1-checkov-broad | 9 | 2 (2.16, 3.1.1) | 0.44 (4/9) [0.19, 0.73] | 0.91 [0.81, 1.00] | 0.14 |

도구를 서로 비교할 때는 보고서의 "common item set" 표(모든 도구가 대응 검사를 가진 9개 항목)와 항목 단위 쌍체 비교(부트스트랩 구간, 부호 검정, Holm 보정)를 봅니다. 9개 항목에서 ours-static과 Checkov narrow의 VDR 차이는 0.09 [−0.05, 0.22], 부호 검정 p=0.375(Holm 보정 후 1.0)로, 차이가 있다고 말할 수 없습니다.

이 수치는 **작은 합성 fixture(53개)와 1인 작성 분류에서 나온 예비 결과**입니다. 항목당 위반 변이체가 3~6개라 신뢰구간이 넓습니다(`prereg/v0.1.md`). fixture와 정책을 같은 작성자가 LLM 보조로 만들었으므로 ours-static에 유리할 수 있습니다([DESIGN.md §12](DESIGN.md#12-위험-한계-타당성-위협)). 도구 우열의 근거로 쓰지 마세요.

#### v0.3 연구 실행: Floci 전체, Moto 대 Floci 독립 쌍, E_strict/E_lenient

실행(2026-12-02, 커밋 `63cffba`, 새 clone에서 백그라운드, Docker 공용 잠금 안에서 Floci 컨테이너 하나): `uv run abt runtime run experiments/v0.3-runtime-pairs.yaml`. 53개 fixture 전체를 Moto PyPI(작업자 4)와 Floci(작업자 1)에서 돌렸고, 시간 상한 없이 49분 28초(Floci 2,965초, Moto 454초) 걸렸습니다. 결과 파일은 [releases/v0.3.0/v0.3-runtime-pairs-18c6c9873b3d/](releases/v0.3.0/v0.3-runtime-pairs-18c6c9873b3d/)에 있습니다.

| 지표 | Moto PyPI | Floci |
|---|---|---|
| Deploy Success | 0.89 (47/53) | 0.98 (52/53) |
| \|Q_v,b\| | 11 | 11 |
| VC (전체 fixture, ours-static은 0.91) | 0.82 (9/11) | 0.73 (8/11) |
| macro VDR / FPR | 0.87 / 0.00 | 0.95 / 0.09 |
| 배포 조건부 VC | 1.00 (8/8) | 0.70 (7/10) |
| Static–Runtime agreement | 1.00 (91/91), κ 1.0 | 0.92 (98/106), κ 0.84 |
| fixture당 평균 | 32.1초 | 55.9초 |
| egress gate 거부 / 컨테이너 외부 상대 | 0 / — | 0 / 0 (표본 53회) |

- **Moto 대 Floci 독립 쌍 agreement: 0.96 (163/170), κ 0.91**, comparable rate 0.29. 계보가 다른 두 구현이라 공유 구현 쌍이 아닙니다(DESIGN §6.3). 일치는 에뮬레이터끼리의 일치이고 AWS와의 일치가 아닙니다.
- **E_strict(두 계보가 모두 확인) 8개**: 2.8, 2.9, 2.13, 2.16, 3.1.1, 3.2.1, 3.2.2, 3.3.1. **E_lenient만 3개**: 2.14, 3.1.4, 3.2.3. 세 항목 모두 Floci 쪽 불일치 때문입니다. 2.14는 `ListPolicies(OnlyAttached)` 필터 무시(비교한 12개 fixture 중 정답이 `pass`인 6개를 `fail`로 냄), 3.1.4는 `s3/m-pab-dropped`(새 버킷에 차단 설정을 켜서 돌려줌), 3.2.3은 `rds/m-public-aurora-default-subnet`(비공개로 만듦). v0.2 Floci 표본에서 본 편차와 같고, 전체 53개에서 새 편차 원인은 나오지 않았습니다.
- 편차 25건(`deviations.json`). Moto 16건: RDS 인스턴스가 둘 이상인 fixture 5개의 apply 실패(항목 3개씩 `error`)와 `ec2_instance/equiv-profile-name` 1건. Floci 9건: 2.14 오탐 6건(정답이 `pass`인 fixture), 3.1.4와 3.2.3 각 1건, profile fixture 1건. **사람 판정은 아직 아무도 하지 않았습니다.**
- 이 실행의 결정성(같은 커밋 두 번)은 Floci 쪽을 다시 돌려 확인하지 않았습니다. 아래 "v0.3 실물 검증"에서 Moto PyPI 부분만 HEAD에서 두 번 돌려 비교했습니다.

#### Checkov 기준선(B1, 선택)

```sh
uv sync --frozen --extra checkov
uv run abt run experiments/v0.1-static.yaml --with-checkov
```

Checkov는 API 키 없이 `--skip-download`로, 자격 증명을 격리한 환경에서 실행합니다. Checkov가 실패하면(종료 코드 2 이상, JSON이 아닌 출력) 해당 항목은 `na`가 아니라 `error`로 기록되고 보고서의 Errors 절에 원인이 남습니다. 네트워크 없이 끝까지 실행되는지는 CI의 `checkov-baseline` job이 [scripts/offline-checkov.sh](scripts/offline-checkov.sh)로 확인합니다(`docker run --network none`, 외부 연결 실패를 먼저 확인). 이 스크립트는 아직 CI에서 한 번도 돌지 않았습니다. 개발 환경에서는 macOS 네트워크 차단 샌드박스로 같은 실행을 확인했습니다. Checkov 검사 ID와 CIS 항목의 대응은 연구자가 만든 [specs/tool-maps/checkov.yaml](specs/tool-maps/checkov.yaml)입니다(정책보다 먼저 커밋).

#### 네트워크가 필요한 단계 (테스트와 분리)

| 명령 | 내려받는 것 | 검증 |
|---|---|---|
| `uv sync --frozen` | PyPI 패키지 | `uv.lock`의 해시 |
| `uv run abt tools fetch [--with-tofu]` | OPA v1.23.0, (선택) OpenTofu v1.13.10 | `tools.lock.json`의 SHA-256. 다르면 거부 |
| `uv run abt fixtures plan` | 첫 `tofu init` 때 AWS provider 6.74.0 | `fixtures/_provider/.terraform.lock.hcl`의 해시 |
| `uv run abt runtime prepare [--with-docker]` | AWS provider 6.74.0을 `.work/plugin-cache`에, (선택) Moto 이미지 | provider는 lock 해시, 이미지는 `emulators.lock.json`의 digest로 받음. 이후 apply는 이 캐시를 읽기 전용 미러(`-plugin-dir`)로만 씀 |
| `uv run abt catalog crosscheck` | Prowler 5.53.0의 CIS 7.0 매핑 | 고정 커밋 URL + SHA-256 |
| `uv run abt check-cis-text --fetch-prowler-reference` | 같은 파일(CIS 문구 검사의 참조로 씀. `.work/`에만 저장, 커밋하지 않음) | 고정 커밋 URL + SHA-256 |

`abt fixtures plan`은 fixture를 고쳤을 때만 필요합니다. 생성된 `plan.json`은 커밋돼 있고, `abt fixtures verify`(오프라인)가 입력 해시와 맞는지 확인합니다. plan 단계는 가짜 자격 증명과 닫힌 루프백 포트(`127.0.0.1:9`) endpoint를 쓰므로 AWS에 닿지 않습니다.

### v0.2까지의 연구 기능

**되는 것 (v0.2 런타임, 실제 도구로 끝까지 실행해 확인)**
- 백엔드 B: Moto 5.2.6. PyPI 패키지(`B-moto-pypi`, `uv.lock`)와 이미지(`B-moto-docker`, `emulators.lock.json`의 digest) 두 형태.
- 백엔드 C: Floci 2.5.0 이미지(`C-floci-docker`, digest). Moto·LocalStack 코드가 없는 별도 구현이라 Moto와 **독립 계보 쌍**이 됩니다. 이미지 진입점이 root로 시작해 권한을 낮추는 방식이라, abt는 처음부터 이미지의 비특권 사용자(1001:0)로 실행합니다(Docker 소켓 없음, 모든 capability 제거). reset API가 없어 fixture마다 컨테이너를 새로 띄웁니다.
- 53개 fixture를 `B-moto-pypi`에서, 표본을 `B-moto-docker`(46개)와 `C-floci-docker`(28개)에서 끝까지 실행했습니다(위 결과, `releases/v0.2.0/`). 이전 커밋에서는 52개 fixture를 세 백엔드에서 동시에 끝까지 실행했습니다.
- 런타임 검사(boto3) 11개 항목, 정적 정책과 같은 항목. 손으로 만든 상태로 pass·fail·na를 확인하는 테스트.
- Deploy Success, Attribute Support, Q_v,b 채점과 배포 조건부 정확도, Static–Runtime agreement와 κ, 백엔드 간 agreement(공유 구현 쌍/독립 쌍 구분), 편차 카탈로그(`deviations.json`), 에뮬레이터로 검증하지 못한 항목 목록과 사유, 실행 시간 실측과 전체 실행 시간 추정.
- 안전장치: 루프백 허용 목록, egress gate, boto3 훅, provider endpoint 검사, 컨테이너 규칙과 그 테스트. 컨테이너 소켓 표본(측정만, 차단 아님).
- 중간 실패 처리: 기동 실패, 실행 도중 reset·apply 실패, 시간 상한을 fixture 단위로 기록하고 실행을 미완으로 표시합니다. 컨테이너 삭제 실패는 `manifest.json`과 `timing.md`에 남깁니다.
- 사람 판정 양식: `abt runtime adjudication-form results/<run_id>`가 빈 판정 양식(CSV, `INCOMPLETE` 표시)을 만듭니다. 절차는 [docs/adjudication.md](docs/adjudication.md). **판정은 아직 아무도 하지 않았습니다.**

**되는 것 (v0.1부터)**
- G0 카탈로그: CIS 7.0.0 전 70개 항목. 분류는 1인 초안(`review_status: draft`)이고, 4개는 주제를 확인하지 못해 미분류입니다. 버전 선택 근거는 [specs/cis/VERSION](specs/cis/VERSION)에 있습니다.
- 정적 정책(OPA Rego v1) 11개 항목: IAM 2.8, 2.9, 2.13, 2.14, 2.16, Storage 3.1.1, 3.1.4, 3.2.1, 3.2.2, 3.2.3, 3.3.1. `opa test` 52건. 2.14는 provider 스키마에서 뽑은 IAM 정책 연결 경로 13개([specs/provider/](specs/provider/))를 모두 봅니다.
- 합성 fixture 53개: 준수 14개, 단일 위반 변이체 39개. 모든 항목이 최소 수량(위반 3개, 준수 2개)을 채웁니다. 변이체의 영향 항목 집합은 plan diff로 자동 계산하고, 사람이 검토한 `expected.yaml`과 대조합니다. 검토되지 않은 후보 항목이 있으면 `abt run`이 멈춥니다.
- 채점: VDR, FPR, Abstain, VDR·FPR의 error→fail 민감도, Q_v(도구별, 공통), VC, VC^0.9, micro 평균, VDR_multi, Wilson 구간, 항목 군집 부트스트랩(10,000회), 도구 간 쌍체 차이와 부호 검정(Holm 보정). 카탈로그 기준 DeclarativeCoverage와 S-state 비율(partial 0.5 가중, 섹션·Level별 분해). 판정 규칙은 손 계산 단위 테스트와 골든 `scores.json`으로 고정합니다.
- 기준선: B0(항상 pass/fail), B1 Checkov(선택).
- CIS 문구 검사 `abt check-cis-text`: CIS 참조 텍스트와 12단어 연속 일치를 찾습니다. CI는 고정된 Prowler 매핑의 CIS 필드를 참조로 내려받아 실제로 검사합니다(현재 0건).
- CI(`.github/workflows/ci.yml`): 비밀값이 필요 없는 job만 있습니다. lint, 검증, 테스트, 두 번 실행 비교, Checkov job.

**알려진 측정 결과**: ours-static이 정답과 다른 판정은 1건입니다. 생략된 EFS `encrypted`(3.3.1)는 AWS 문서에 기본값이 없어 정적으로 판정할 수 없으므로 `na`입니다. 이전 판에서 "정적 검사의 한계"로 보고한 나머지 4건은 정책이 판정하지 않았던 것이었습니다(정적으로 판정 가능). 지금은 설정에서 생략된 속성을 문서화된 AWS 기본값으로 판정하고, 데이터 소스로 만든 정책 문서는 그 설정식으로 판정합니다. 테스트는 불일치를 "정적 판정 불가"와 "정책 미구현"(strict xfail)으로 나눠 고정합니다.

연구 쪽에서 아직 안 되는 것은 위 "안 되는 것 (v0.3)"의 마지막 항목들과 [DESIGN.md §13](DESIGN.md#13-로드맵)에 있습니다.

### 무엇을 측정하나

| 질문 | 지표 |
|---|---|
| CIS 항목 중 몇 %를 계정 없이 자동 검증할 수 있나? | Declarative Coverage, Reproducible Automated Coverage (RAC, 엄격/완화) |
| 테스트가 위반 구성은 잡고 준수 구성은 통과시키나? | Violation Detection Recall (VDR), FPR, Abstain, Validated Coverage |
| 서로 독립인 에뮬레이터들의 판정이 일치하나? | Deploy Success, Attribute Support, 계보별 Agreement와 κ |
| 실행한 도구(Prowler)가 **검증 가능한 항목 범위 안에서** 주장하는 커버리지 중 실제로 검증되는 비율은? | Claim Precision / Claim Gap. Security Hub는 문서상 주장 비교만 합니다 |
| IaC 밖 변경(drift)을 정적 검사가 놓치나? (v0.5) | Drift Detection Rate |

정답 데이터는 이 프로젝트가 직접 만든 Terraform 픽스처입니다. 세 종류로 구성합니다.
- 준수 기준선
- CIS 항목별 위반 변이체
- 배포 후 API로 상태를 바꾸는 drift 시나리오

가설과 판정 기준은 v0.1 시작 시점에 사전 등록합니다. 관련 선행 연구와 이 프로젝트가 메우려는 공백은 [DESIGN.md §4.3](DESIGN.md#43-선행-연구와-관련-자료)에 정리했습니다.

### 구성 요소 (설계 전체. 구현 범위는 위 절)

- **정적**: OpenTofu `plan` JSON을 Conftest(Rego) 정책으로 검사합니다.
- **런타임**: 에뮬레이터에 apply한 뒤 pytest와 boto3로 상태를 조회합니다.
- **에뮬레이터 백엔드**(구현 계보를 구분합니다):
  - LocalStack Community 4.14.0: 마지막 무계정 버전입니다. digest로 고정하고, 소스 빌드 경로도 둡니다. IAM·STS·Config·EC2 같은 서비스는 내부적으로 Moto가 처리하고, CloudTrail은 Community판에 없습니다.
  - Moto server
  - Floci: Moto·LocalStack에 의존하지 않는 별도 Java 코드베이스입니다. CloudTrail·Config·IAM 항목을 서로 다른 구현 2개로 확인하려면 Floci가 필요합니다.
  - 서비스별 구현 계보는 [DESIGN.md §7.3](DESIGN.md#73-에뮬레이터-백엔드-전략)에 있습니다.
  - (선택) 현행 LocalStack: auth token이 필요합니다.
- **비교 기준선**
  - Checkov: 정확도만 비교합니다. 오픈소스판에는 CIS AWS 대응표가 없어서(API 키가 있을 때만 플랫폼에서 받음) 커버리지 주장은 비교하지 않습니다.
  - Prowler: CIS 7.0 매핑으로 실행합니다(7.1 매핑은 아직 없음).
  - (선택) Trivy
  - Security Hub CIS 대응표: 문서상 비교만 합니다.

> **참고: LocalStack 배포 방식 변경**
> - 2026-03-23 릴리스(v2026.03)부터 LocalStack은 실행할 때 auth token(계정)이 필요합니다.
> - 무계정 Community 저장소는 아카이브 상태입니다.
> - 이 프로젝트는 계정 없이 재현할 수 있어야 하므로, 아카이브된 마지막 무계정 버전과 Moto, Floci를 기본 경로로 씁니다.
> - 자세한 내용은 [DESIGN.md §7.3](DESIGN.md#73-에뮬레이터-백엔드-전략)을 보세요.

## 명령

| 명령 | 하는 일 |
|---|---|
| `abt scan iac PATH` | 내 Terraform/OpenTofu 디렉터리, plan JSON, state JSON 점검 (위 "내 데이터로 5분 안에 써 보기") |
| `abt scan account [--profile P] [--region R ...]` | 내 AWS 계정 읽기 전용 점검, `--print-iam-policy` |
| `abt scan list-checks` | 모드별 점검 항목 |
| `abt catalog validate` | 카탈로그 스키마 검증 |
| `abt fixtures verify` | 커밋된 plan JSON과 입력 해시 대조(오프라인) |
| `abt run <experiment.yaml> [--with-checkov]` | 평가와 채점, `results/<run_id>/` 생성 |
| `abt check-cis-text [--reference PATH]` | CIS 문구 중복 검사 |
| `abt runtime run <experiment.yaml> [--backend ID] [--only PREFIX]` | 에뮬레이터 런타임 실행과 채점, `results/<run_id>/` 생성 |
| `abt runtime adjudication-form results/<run_id>` | 편차·불일치에 대한 빈 사람 판정 양식 |
| `abt runtime prepare [--with-docker]` | 네트워크 단계(위 표) |
| `abt runtime run <experiment.yaml> --resume`, `--time-cap SECONDS` | 끊긴 실행 이어 가기, 시간 상한 변경(0은 없음) |
| `abt verify account --backend ID` | 데모 계정을 에뮬레이터에 apply하고 계정 점검을 끝까지 실행해 기대 판정과 비교 |
| `abt tools fetch [--with-tofu]`, `abt fixtures plan`, `abt catalog crosscheck` | 네트워크 단계(위 표) |

## 안전 원칙

- 연구 실험은 **로컬 에뮬레이터에서만** 실행합니다.
- 사용자 기능 `abt scan account`는 사용자가 준 자격 증명으로 그 계정을 **읽기 전용**으로 읽습니다. 허용 목록 밖의 호출은 코드가 전송 전에 막습니다. 취약점 보고는 [SECURITY.md](SECURITY.md)를 따라 비공개로 해 주세요.
- `abt scan iac <dir>`는 AWS에 요청하지 않습니다(가짜 자격 증명, 로컬 Moto, egress gate).
- 연구용 실계정 보정 경로(E6, 미구현)는 다음 조건이 모두 있을 때만 동작하도록 설계합니다.
  - 본인 소유의 샌드박스 계정
  - 명시적 플래그
  - 계정 허용 목록
  - 비용 상한(1회 실행 약 USD 5로 추정, [DESIGN.md §7.5](DESIGN.md#75-e6-실계정-보정-선택))
- 실제 자격 증명, 계정 정보, 실데이터는 쓰지 않습니다.
- 에뮬레이터 컨테이너는 루프백에만 바인딩합니다. Docker 소켓은 마운트하지 않습니다. 실행 후 컨테이너(이름 `abt-emu-*`)는 지웁니다.
- 런타임 경로의 요청은 로컬 egress gate를 지나며, 에뮬레이터가 아닌 곳으로 가는 요청은 거부됩니다(위 "에뮬레이터 런타임").
- `fixtures/`의 변이체와 `examples/account-demo/`는 **일부러 안전하지 않게 만든 구성입니다.** 실제 계정에 적용하지 마세요.

## 라이선스

- 이 저장소의 코드와 문서: [MIT](LICENSE). 커밋한 서드파티 자료(식별자, provider 해시, plan 출력)의 출처는 [NOTICE](NOTICE)에 있습니다. 저작권자 표기 `CH015`는 프로젝트 소유자의 공개 GitHub 핸들(`ch015`)입니다.
- CIS Benchmark 본문은 Center for Internet Security의 저작물입니다. 무료 PDF는 비상업 용도로 제공되며, CIS 약관은 CC BY-NC-SA 4.0으로 연결됩니다.
  - 이 저장소는 CIS 본문을 재배포하지 않습니다. 항목 번호와 자체 작성한 요약만 담습니다.
  - 외부 도구 출력(예: Prowler 결과)도 CIS 문구 필드를 제거한 뒤에만 공개 결과에 넣습니다.
- 외부 도구와 컨테이너 이미지에는 각자의 라이선스와 이용 조건이 적용됩니다.
  - **LocalStack 이미지**: 2026-03-23 시행 LocalStack 이용약관은 컨테이너 이미지를 대상에 포함하며, 비상업 조건과 재배포 금지 조건을 둡니다. 과거 Community 이미지에도 이 약관이 적용되는지는 확인되지 않았습니다. 사용 전에 약관을 직접 확인하세요. 이 프로젝트는 Apache-2.0 소스로 직접 빌드하는 경로도 제공할 예정입니다. 원본 Dockerfile은 빌드 중 고정되지 않은 패키지를 내려받으므로, 이를 고정한 수정 Dockerfile을 쓰고 기능 동등성을 목표로 합니다(공개 이미지와 비트 단위로 같지는 않습니다).
  - **현행 LocalStack**: LocalStack 계정이 필요하고, 해당 플랜의 조건(무료 Hobby 플랜은 비상업 용도)에 동의해야 합니다.

## 생성 AI 사용 공개

이 저장소의 설계 문서와 v0.1–v0.3 코드, 정책, fixture, 문서는 LLM(Anthropic Claude)의 보조를 받아 작성했습니다. 커밋별 기록은 [docs/ai-use.md](docs/ai-use.md)에 있습니다. 사실 관계는 1차 출처로 확인했습니다. 판정에는 LLM을 쓰지 않습니다. 작성 규칙과 작성 보조 비용 추정은 [DESIGN.md §3.4](DESIGN.md#34-생성-ai-보조-작성-정책)에 있습니다.

## 로드맵

| 버전 | 내용 |
|---|---|
| v0.1 | 카탈로그, 정적 정책, 사전 등록 |
| v0.2 | 에뮬레이터 런타임 (Moto, Floci. LocalStack 미구현) |
| v0.3 | 실사용 경로: `abt scan iac`, `abt scan account`, 보고서·SARIF, 도구 설치. 연구: Floci 전체, 독립 쌍, E_strict |
| v0.4 | 비교 도구(Prowler, Trivy, Security Hub), 전 섹션과 정답 품질 |
| v0.5 | drift |
| v1.0 | 벤치마크 동결 |

자세한 내용은 [DESIGN.md §13](DESIGN.md#13-로드맵)을 보세요.
