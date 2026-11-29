# aws-baseline-tests

> **상태: 설계 단계 (코드 없음).** 이 README는 초안입니다. 설계 전체는 [DESIGN.md](DESIGN.md)에 있습니다. 독립 설계 검토를 반영했습니다(검토 기록은 저장소 밖에 별도 보관).

CIS AWS Foundations Benchmark 기준선을 두 가지 테스트로 표현합니다. 하나는 **IaC 정책 테스트(OPA/Conftest)**이고, 다른 하나는 **에뮬레이터 런타임 테스트**입니다. 이 테스트들로 실제 AWS 계정 없이 재현 가능하게 검증하는 연구 프로젝트입니다.

*Expressing the CIS AWS Foundations Benchmark as policy-as-code and emulator-based tests, and measuring how much of it can be verified reproducibly without an AWS account.*

## 무엇을 측정하나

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

## 구성 요소 (계획)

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

## 사용법

아직 없습니다. 계획된 CLI는 다음과 같습니다.

```sh
abt run experiments/v0.1-static.yaml
```

## 안전 원칙

- 기본 실험은 **로컬 에뮬레이터에서만** 실행합니다.
- 실제 AWS 경로는 다음 조건이 모두 있을 때만 동작하도록 설계합니다.
  - 본인 소유의 샌드박스 계정
  - 명시적 플래그
  - 계정 허용 목록
  - 비용 상한(1회 실행 약 USD 5로 추정, [DESIGN.md §7.5](DESIGN.md#75-e6-실계정-보정-선택))
- 실제 자격 증명, 계정 정보, 실데이터는 쓰지 않습니다.
- 에뮬레이터 컨테이너는 루프백에만 바인딩합니다. Docker 소켓은 마운트하지 않습니다.
- `fixtures/mutants/`의 구성은 **일부러 안전하지 않게 만든 것입니다.** 실제 환경에 적용하지 마세요.

## 라이선스

- 이 저장소의 코드와 문서: [MIT](LICENSE). 저작권자 표기 `CH015`는 프로젝트 소유자의 공개 GitHub 핸들(`ch015`)입니다.
- CIS Benchmark 본문은 Center for Internet Security의 저작물입니다. 무료 PDF는 비상업 용도로 제공되며, CIS 약관은 CC BY-NC-SA 4.0으로 연결됩니다.
  - 이 저장소는 CIS 본문을 재배포하지 않습니다. 항목 번호와 자체 작성한 요약만 담습니다.
  - 외부 도구 출력(예: Prowler 결과)도 CIS 문구 필드를 제거한 뒤에만 공개 결과에 넣습니다.
- 외부 도구와 컨테이너 이미지에는 각자의 라이선스와 이용 조건이 적용됩니다.
  - **LocalStack 이미지**: 2026-03-23 시행 LocalStack 이용약관은 컨테이너 이미지를 대상에 포함하며, 비상업 조건과 재배포 금지 조건을 둡니다. 과거 Community 이미지에도 이 약관이 적용되는지는 확인되지 않았습니다. 사용 전에 약관을 직접 확인하세요. 이 프로젝트는 Apache-2.0 소스로 직접 빌드하는 경로도 제공할 예정입니다. 원본 Dockerfile은 빌드 중 고정되지 않은 패키지를 내려받으므로, 이를 고정한 수정 Dockerfile을 쓰고 기능 동등성을 목표로 합니다(공개 이미지와 비트 단위로 같지는 않습니다).
  - **현행 LocalStack**: LocalStack 계정이 필요하고, 해당 플랜의 조건(무료 Hobby 플랜은 비상업 용도)에 동의해야 합니다.

## 생성 AI 사용 공개

이 저장소의 설계 문서는 LLM(Anthropic Claude)의 보조를 받아 작성했습니다. 사실 관계는 1차 출처로 확인했습니다. 판정에는 LLM을 쓰지 않습니다. 앞으로의 작성 규칙과 작성 보조 비용 추정은 [DESIGN.md §3.4](DESIGN.md#34-생성-ai-보조-작성-정책)에 있습니다.

## 로드맵

| 버전 | 내용 |
|---|---|
| v0.1 | 카탈로그, 정적 정책, 사전 등록 |
| v0.2 | 에뮬레이터 런타임 |
| v0.3 | 비교 도구 |
| v0.4 | 전 섹션과 정답 품질 |
| v0.5 | drift |
| v1.0 | 벤치마크 동결 |

자세한 내용은 [DESIGN.md §13](DESIGN.md#13-로드맵)을 보세요.
