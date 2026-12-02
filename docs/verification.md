# v0.3 실사용 검증 기록

이 문서는 v0.3의 사용자 기능(`abt scan iac`, `abt scan account`)을 **실제 공개 데이터와 로컬의 실제 환경**으로 끝까지 실행한 기록입니다. 합성 fixture로만 확인한 기능은 여기에 "검증됨"으로 적지 않습니다. 모든 실행은 개발 기기 한 대(macOS arm64, Python 3.12, OpenTofu 1.13.10, OPA 1.23.0, Rancher Desktop Docker Engine 29.9.2)에서 했습니다.

**실제 AWS 계정에서는 검증하지 않았습니다.** 이 프로젝트는 실제 계정에 요청을 보내지 않습니다.

## 1. `abt scan iac`: 공개 Terraform 모듈 예제

대상: terraform-aws-modules 프로젝트(Apache-2.0)의 7개 저장소, 예제 14개. 태그와 커밋을 [experiments/v0.3-public-modules.yaml](../experiments/v0.3-public-modules.yaml)에 고정했습니다. 모듈 코드는 이 저장소에 복사하지 않습니다.

명령(2026-12-02, 커밋 `63cffba`의 코드. 스크립트는 그대로 `da411aa`에 커밋):

```sh
uv run python scripts/scan-public-modules.py     # 저장소를 고정 커밋으로 clone, 예제마다 abt scan iac <dir>
```

스크립트는 예제마다 CLI(`abt scan iac <example dir> --out ...`)를 그대로 부릅니다. 디렉터리 점검이므로 예제마다 임시 사본에서 `tofu init`(provider·모듈은 공개 레지스트리에서)과 로컬 Moto 대상 `tofu plan`이 돌았습니다. provider는 예제가 허용하는 범위에서 `hashicorp/aws` 6.74.0이 선택됐습니다. 14개 실행 모두 egress gate 거부 0건이었습니다.

| 저장소@태그 (커밋) | 예제 | 종료 코드 | 시간(초) | 리소스 | fail | pass | 미정 | 실패 항목 |
|---|---|---|---|---|---|---|---|---|
| terraform-aws-s3-bucket@v5.18.0 (`65413dd`) | complete | 1 | 33.7 | 21 | 1 | 2 | 0 | 3.1.1 |
| terraform-aws-s3-bucket@v5.18.0 (`65413dd`) | account-public-access | 0 | 24.8 | 1 | 0 | 0 | 0 | - |
| terraform-aws-security-group@v6.0.0 (`58d8e89`) | complete | 1 | 29.1 | 68 | 2 | 3 | 0 | 4.7, 6.2 |
| terraform-aws-vpc@v6.9.0 (`de96717`) | simple | 1 | 24.2 | 13 | 2 | 3 | 0 | 4.7, 6.2 |
| terraform-aws-vpc@v6.9.0 (`de96717`) | complete | 2 | 20.3 | - | - | - | 0 | - |
| terraform-aws-vpc@v6.9.0 (`de96717`) | flow-log | 1 | 24.2 | 97 | 1 | 4 | 3 | 6.2 |
| terraform-aws-vpc@v6.9.0 (`de96717`) | network-acls | 1 | 17.9 | 86 | 2 | 3 | 0 | 4.7, 6.2 |
| terraform-aws-rds@v7.2.2 (`175da04`) | complete-postgres | 1 | 29.7 | 43 | 2 | 8 | 0 | 4.7, 6.2 |
| terraform-aws-rds@v7.2.2 (`175da04`) | complete-mysql | 1 | 25.1 | 39 | 2 | 7 | 0 | 4.7, 6.2 |
| terraform-aws-iam@v6.12.0 (`b14e67d`) | iam-account | 1 | 18.6 | 2 | 1 | 0 | 1 | 2.8 |
| terraform-aws-iam@v6.12.0 (`b14e67d`) | iam-user | 1 | 19.5 | 9 | 1 | 1 | 0 | 2.13 |
| terraform-aws-iam@v6.12.0 (`b14e67d`) | iam-group | 0 | 19.4 | 8 | 0 | 2 | 0 | - |
| terraform-aws-kms@v4.2.2 (`d25e459`) | complete | 1 | 19.9 | 21 | 1 | 0 | 0 | 4.6 |
| terraform-aws-ec2-instance@v6.4.1 (`294fb89`) | complete | 1 | 26.6 | 103 | 4 | 5 | 0 | 2.14, 4.6, 4.7, 6.2 |

"미정"은 판정이 apply 후에야 정해지는 값에 걸린 항목 수입니다. 전체 14개 중 13개가 plan과 판정까지 끝났고(리소스 합 511개), 1개는 plan 단계에서 실패했습니다.

**실패 판정을 원본 코드와 대조한 결과**(모두 실제 설정과 일치):
- `iam-account` 2.8: 예제가 `minimum_password_length = 6`을 줍니다.
- `iam-user` 2.13: `iam_user2`에 인라인 정책(`aws_iam_user_policy.inline`)이 붙습니다.
- `ec2-instance` 2.14: 예제가 인스턴스 역할에 `AdministratorAccess`를 붙입니다(`iam_role_policies`). 4.6: 예제 루트의 `aws_kms_key.this`가 회전을 켜지 않습니다(provider 기본값 false).
- `kms` 4.6: 예제의 키 3개 중 2개가 `enable_key_rotation = false`입니다.
- `s3-bucket` complete 3.1.1: 버킷 3개 모두 `attach_deny_insecure_transport_policy`를 켜지 않아 TLS 거부 정책이 없습니다.
- 6.2(`security-group`, `vpc`, `rds`, `ec2-instance`): `terraform-aws-vpc` 모듈이 기본 NACL을 관리하며 기본값으로 0.0.0.0/0·::/0의 모든 인바운드를 허용합니다. `network-acls` 예제에서는 이에 더해 TCP 1024–65535를 0.0.0.0/0에서 허용하는 규칙(3389 포함)이 9개 리소스에서 걸렸습니다. 이 기록은 규칙 번호 순서를 보기 전의 판정입니다. 순서를 보게 된 뒤 다시 실행한 결과는 §5 "다시 실행"에 있습니다(판정은 같음).
- 4.7: VPC를 만들고 흐름 로그를 켜지 않은 예제들입니다.

**통과 판정 예**: `security-group` complete의 보안 그룹 규칙 37개(인라인, `aws_vpc_security_group_ingress_rule`)는 22·3389를 0.0.0.0/0에 열지 않아 6.3이 pass입니다(예제의 0.0.0.0/0 규칙은 egress뿐). `rds` 예제는 3.2.1–3.2.3이 모두 pass입니다.

**판정하지 못한 것**:
- `vpc/complete`: 예제의 `aws_vpc_endpoint_service` 데이터 소스(`DescribeVpcEndpointServices`)를 Moto가 지원하지 않아 plan이 실패했습니다(종료 코드 2, 오류 원문을 stderr로 출력). 실제 계정의 plan JSON을 주면 점검할 수 있습니다.
- `vpc/flow-log` 4.7(미정 3): 흐름 로그의 `vpc_id`가 모듈 안 `local` 값을 거쳐 VPC를 가리켜, plan JSON만으로 어느 VPC에 붙는지 연결하지 못했습니다. 그래서 fail 대신 미정으로 둡니다.
- `iam-account` 2.9(미정 1): 모듈이 `password_reuse_prevention = var.password_reuse_prevention`(값 `null`)을 넘깁니다. 생략과 같은 뜻이지만 plan에는 "설정식 있음 + 값 미정"으로 나타나 미정으로 둡니다.

출력 일부(`ec2-instance` complete, 예제 디렉터리 기준 상대 경로):

```
$ abt scan iac complete --only 2.14,4.6,6.3,6.7
| status | CIS | level | check | region | detail |
|---|---|---|---|---|---|
| FAIL | 2.14 | L1 | No attached policy allows "*" on "*" | - | 1 of 1 resource(s) fail |
| FAIL | 4.6 | L2 | Customer managed KMS keys rotate | - | 1 of 1 resource(s) fail |
| pass | 6.3 | L1 | No security group allows SSH or RDP from 0.0.0.0/0 | - | 16 resource(s) pass |
| pass | 6.7 | L1 | EC2 instances require IMDSv2 | - | 12 resource(s) pass |

### 4.6 Customer managed KMS keys rotate: fail
- `aws_kms_key.this` (main.tf:418)
Fix: Set enable_key_rotation = true on symmetric customer managed keys (CLI: aws kms enable-key-rotation --key-id <id>).
abt scan iac: 2 fail, 0 error, 2 pass, 0 n/a -> exit 1
```

### 큰 입력

`ec2-instance` complete 예제의 실제 plan JSON(리소스 103개)을 `scripts/scale-plan.py`로 child module 복제해 늘렸습니다. 늘린 plan은 실제 plan이 아니라 실제 plan의 복제본입니다. `/usr/bin/time -l uv run abt scan iac <file> --stdout none --out <dir>`:

| 리소스 | 파일 크기 | 전체 시간 | OPA 평가 | 최대 메모리 | 판정 |
|---|---|---|---|---|---|
| 103 | 1.1 MiB | 3.3초 | 0.25초 | 57 MB | 4 fail, 5 pass |
| 1,030 | 9.8 MiB | 4.1초 | 1.0초 | 189 MB | 같음 |
| 5,150 | 48.7 MiB | 10.7초 | 6.9초 | 0.84 GB | 같음 |
| 10,300 | 97.4 MiB | 19.0초 | 14.6초 | 1.53 GB | 같음 |

처리량은 OPA 평가 기준 초당 약 700개 리소스(1만 개 규모)입니다.

## 2. `abt scan account`: 데모 계정을 로컬 에뮬레이터에 만들어 점검

대상: [examples/account-demo/main.tf](../examples/account-demo/main.tf)(IAM 암호 정책·사용자·역할, KMS 키 2개, S3 버킷 3개와 계정 수준 차단, CloudTrail, Config, VPC 2개와 흐름 로그, 보안 그룹, EC2 인스턴스, EFS. 일부러 약한 설정 포함). 기대 판정: [expected.yaml](../examples/account-demo/expected.yaml).

명령(2026-12-03, Docker 공용 잠금 안에서 컨테이너 하나씩):

```sh
uv run abt verify account --backend B-moto-pypi
uv run abt verify account --backend C-floci-docker --backend B-moto-docker
```

`abt verify account`는 에뮬레이터를 127.0.0.1에 띄우고 고정된 OpenTofu·provider로 데모 계정을 apply한 뒤, 사용자 기능과 같은 읽기 전용 세션(허용 목록 훅 포함)으로 33개 항목을 점검합니다. 실제 계정 점검과 다른 점은 endpoint와 가짜 자격 증명뿐입니다.

| 백엔드 | apply | 점검 시간 | 기대와 같은 항목 | 다른 항목과 원인 |
|---|---|---|---|---|
| C-floci-docker (Floci 2.5.0) | 성공, 리소스 36개 | 40.3초 | **33/33** | 없음. 2.14의 근거에 Floci `OnlyAttached` 편차로 보이는 `AWSMcpServiceActionsFullAccess`가 함께 나옴 |
| B-moto-docker (Moto 5.2.6 이미지) | `aws_cloudtrail`만 실패 | 13.9초 | 28/33 | 2.18 `error`(Moto에 Access Analyzer 없음, HTTP 500). 4.1·4.2·4.4·4.5: provider의 `CreateTrail`에 Moto가 404 `UnknownError`를 돌려 트레일이 없음 |
| B-moto-pypi (Moto 5.2.6 PyPI) | 같음 | 11.8초 | 28/33 | 같음 |

세 실행 모두 apply 중 egress gate 거부 0건, Docker 백엔드의 컨테이너 소켓 표본에서 외부 상대 0건이었습니다. Moto의 `CreateTrail` 404는 같은 요청을 boto3로 보내면 재현되지 않아(트레일이 만들어짐) provider(aws-sdk-go-v2)와 Moto 사이의 차이로 보고, 원인은 더 좁히지 않았습니다 ⚠️. 결과 파일: [releases/v0.3.0/account-verify/](../releases/v0.3.0/account-verify/).

출력 일부(Floci, `comparison.md`):

```
| 2.10 | fail | fail | console users without MFA: abt-demo-console |
| 2.15 | pass | pass | AWSSupportAccess on role(s) abt-demo-support |
| 4.1 | pass | pass | multi-region trail(s) logging: abt-demo-trail |
| 4.3 | pass | pass | recording all types: default |
| 6.3 | fail | fail | 22/3389 open to 0.0.0.0/0: sg-f121e1a85441630cd |
| 6.7 | fail | fail | IMDSv1 allowed on i-706dc32d3e7807d67 |
```

**쓰기 거부**: 단위 테스트가 에뮬레이터 세션과 사용자 자격 증명 세션 모두에서 쓰기 호출(`CreateUser`, `AuthorizeSecurityGroupIngress`, `PutPublicAccessBlock`, `DeleteAccountPasswordPolicy`, `ModifyInstanceMetadataOptions`)이 전송 전에 거부되는지 확인합니다(`tests/test_scan_account.py`). 사용자 자격 증명 세션 테스트는 가짜 키와 닫힌 루프백 endpoint로만 돕니다.

### 계정 크기

`uv run python scripts/account-scale.py`(Moto에 사용자 200, 역할 100, 보안 그룹 300, 버킷 100, KMS 키 50을 만든 뒤 CLI로 점검): 점검 25.8초, 33개 항목. 가장 느린 항목은 2.18(Moto가 500을 돌려 재시도, 16.9초), 2.14(5.4초, 역할·사용자마다 정책 조회), 2.13(3.0초). 실제 AWS의 API 지연과 throttling은 반영되지 않습니다.

## 3. 연구 실행: Floci 전체와 Moto 대 Floci 독립 쌍

`uv run abt runtime run experiments/v0.3-runtime-pairs.yaml`(커밋 `63cffba`, 새 clone, 49분 28초). 결과와 해석은 README "v0.3 연구 실행"과 [releases/v0.3.0/](../releases/v0.3.0/)에 있습니다. 독립 쌍 agreement 0.96(163/170), κ 0.91, E_strict 8개, E_lenient만 3개.

## 4. 새 clone 실물 검증 (README 명령 그대로)

2026-12-03, 커밋 `f9d8652`를 임시 디렉터리에 새로 clone해서 실행했습니다. 도구 설치 위치는 다른 작업과 섞이지 않게 `UV_TOOL_DIR`, `UV_TOOL_BIN_DIR`, `ABT_HOME`, `PIPX_HOME`, `PIPX_BIN_DIR`만 임시 디렉터리로 바꿨습니다. 저장소가 아직 비공개라 `git+https://...` 대신 clone 경로로 설치했습니다.

| 단계 | 명령 | 결과 |
|---|---|---|
| 설치 | `uv tool install <clone>` | 1초, `abt 0.3.0` |
| 도구 | `abt tools fetch --with-tofu` (저장소 밖 디렉터리) | OPA·OpenTofu SHA-256 확인, 5초 |
| 디렉터리 점검 | `abt scan iac iam-account --out abt-report` (`terraform-aws-iam` v6.12.0 예제 사본) | 27초, 1 fail(2.8), 종료 코드 1, 4개 파일 생성 |
| plan JSON 점검 | `abt scan iac fixtures/s3/m-tls-dropped/plan.json` | 2초, 종료 코드 1 |
| 잘못된 입력 | `abt scan iac bad.json` | `not JSON (Expecting value at line 1, column 1)`, 종료 코드 2 |
| IAM 정책 | `abt scan account --print-iam-policy` | `docs/iam-policy.json`과 같음 |
| 계정 점검 | `abt scan account --endpoint-url <로컬 Moto> --region us-east-1 --yes --only 2.8,6.3,6.1.1` (실제 계정 대신 로컬 Moto) | 계정 ID·주체·리전 표시, 2 fail 1 pass, 종료 코드 1 |
| 도움말 | `abt scan|scan iac|scan account|scan list-checks|verify account|runtime run|tools fetch --help` | 모두 정상 |
| pipx | `pipx install <clone>` | 설치됨. pipx가 Python 3.14.7을 골랐고(패키지 요구는 3.12–3.13) `abt scan iac`가 동작했지만 3.14는 지원 범위 밖이라 README는 `--python python3.12`를 권합니다 |
| 전체 테스트 | `uv sync --frozen && uv run abt tools fetch && uv run pytest` | 261 passed, 5 skipped(OpenTofu를 받기 전 3건, Checkov extra 1건, 빈 매개변수 1건), 139초 |
| 실도구 테스트 | `abt tools fetch --with-tofu && abt runtime prepare && pytest -m "tofu or docker"` (Docker 잠금 안) | 5 passed, 77초 |
| 결정성 | `abt runtime run experiments/v0.3-runtime-pairs.yaml --backend B-moto-pypi` 두 번 | 424초·404초, 같은 run_id `v0.3-runtime-pairs-bc49f49e1fd9`, 비교 대상 4개 파일 모두 바이트 단위로 같음 |
| 계정 점검 끝까지 | `abt verify account --backend B-moto-pypi` | 28/33(§2와 같은 5개 차이) |
| 비밀값 | `gitleaks detect --source <clone>` | 1건: 테스트의 더미 콘솔 암호(Moto 전용). 값을 바꾸고 `.gitleaksignore`에 그 줄의 지문을 적은 뒤 다시 검사해 0건 |
| 식별자 | 추적 파일에서 개인 경로, 이메일, 다른 프로젝트 이름, 12자리 계정 번호 검색 | 없음(예시 계정 `123456789012`, Floci 기본값 `000000000000`만) |

검증 후 컨테이너 0개, 임시 디렉터리와 에뮬레이터 이미지는 지웠습니다.

## 5. 다시 실행 (구현 리뷰 반영 후)

2026-12-03, 커밋 `dca6e31`(리뷰 반영 코드)에서 §1과 §2를 같은 명령으로 다시 돌렸습니다. 결과 파일은 `releases/v0.3.0/public-modules/`와 `releases/v0.3.0/account-verify/`를 이 실행으로 바꿨습니다.

**공개 모듈 예제 14개.** 판정(종료 코드, fail·pass·미정 수, 실패 항목, 통과 항목)이 §1 표와 모두 같습니다. 시간만 예제당 12.8–23.7초로 다릅니다. `vpc/complete`는 같은 이유로 plan이 실패합니다(종료 코드 2). 바뀐 규칙이 이 예제들에 미친 영향은 다음과 같습니다.
- 6.2는 이제 규칙 번호 순서로 봅니다. 그래도 같은 예제가 fail입니다. `terraform-aws-vpc`가 관리하는 기본 NACL은 규칙 100이 모든 인바운드를 허용하고 그 앞에 deny가 없습니다. `network-acls` 예제의 TCP 1024–65535 허용 규칙도 앞선 deny가 없습니다.
- 6.3·6.4의 "apply 후에만 아는 CIDR은 미정" 규칙(리뷰 M-02)은 처음 구현에서 인라인 규칙이 없는 보안 그룹까지 미정으로 만들었습니다. 이 재실행에서 발견했습니다. provider는 인라인 규칙이 없으면 `ingress` 목록 전체를 계산값으로 plan합니다. 그런 그룹의 실제 규칙은 별도 리소스이고, 별도로 판정됩니다. 그래서 목록 전체가 계산값인 경우는 미정으로 보지 않게 고쳤습니다(`dca6e31`). 고친 뒤 6.3·6.4는 §1과 같습니다.
- abt가 plan 전에 하는 검사(`data "external"`, 저장소 모듈 출처, provider 목록)에 걸린 예제는 없습니다. 예제들이 쓰는 provider는 hashicorp의 aws, random, null, local입니다.

**데모 계정.**

| 백엔드 | apply | 점검 시간 | 기대와 같은 항목 | 다른 항목 |
|---|---|---|---|---|
| C-floci-docker | 성공, 리소스 36개, 18.5초 | 26.7초 | **33/33** | 없음 |
| B-moto-docker | `aws_cloudtrail`만 실패, 19.2초 | 27.8초 | 28/33 | §2와 같음(2.18, 4.1, 4.2, 4.4, 4.5) |
| B-moto-pypi | `aws_cloudtrail`만 실패, 20.5초 | 15.0초 | 28/33 | §2와 같음 |

apply 중 egress gate 거부는 세 백엔드 모두 0건입니다. 트레일이 없을 때의 이유 문구는 이제 "no CloudTrail trail visible from us-east-1"처럼 확인한 리전을 적습니다.

연구 실행(§3)은 다시 돌리지 않았습니다. 리뷰 반영은 사용자 점검 경로(정책 6.2–6.4, 계정 검사, CLI, 출력)만 바꿨습니다. 연구가 쓰는 런타임 검사와 정적 정책 집합은 그대로이고, 골든 테스트도 같은 결과로 통과합니다. 다만 run_id는 코드 해시를 포함하므로 지금 돌리면 다른 run_id가 나옵니다.
