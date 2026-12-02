# aws-baseline-tests 설계 문서 (DESIGN.md)

- 상태: **설계 v0.1.1 + 구현 v0.1(정적 검사만)**. 실제로 구현된 범위는 §13 "v0.1 구현 현황"에 있다. 그 밖의 절(특히 §7 실험, §8.2 디렉터리 구조)은 설계이며, 그 표에 없는 기능은 아직 구현되지 않았다.
- 작성일: 2026-11-29 (같은 날 검토 반영)
- 라이선스: MIT (이 저장소의 코드와 문서). CIS Benchmark 본문, 외부 도구, 컨테이너 이미지는 각자의 라이선스를 따른다(§4 참조).

> **사실 확인 표기 규칙**
> - ✅ **확인**: 작성일 기준으로 1차 출처를 직접 확인함. 1차 출처는 저장소 LICENSE 파일, GitHub API 메타데이터, 소스 파일, Docker Hub API, 공식 문서·블로그다. 확인 방법은 §14 "사실 확인 로그"에 기록.
> - 🔶 **부분 확인**: 일부만 1차 출처로 확인함. 확인되지 않은 범위를 함께 적는다.
> - ⚠️ **미확인**: 일반 지식이나 추정에 기반함. 구현 전에 확인해야 함.
> - ⚖️ **법적 해석 필요**: 사실은 확인했지만 적용 방식이 라이선스 해석에 달려 있음. 이 문서는 법률 자문이 아님.

## 목차

- [0. 한 줄 요약](#0-한-줄-요약)
- [1. 배경과 동기](#1-배경과-동기)
- [2. 연구 질문](#2-연구-질문-research-questions)
- [3. 범위와 비범위](#3-범위와-비범위)
- [4. 표준, 도구, 데이터와 라이선스](#4-표준-도구-데이터와-라이선스)
- [5. 정답(평가) 데이터 구성](#5-정답평가-데이터-구성)
- [6. 평가 지표 정의](#6-평가-지표-정의)
- [7. 실험 설계와 기준선](#7-실험-설계와-기준선)
- [8. 아키텍처와 디렉터리 구조](#8-아키텍처와-디렉터리-구조)
- [9. 재현성](#9-재현성)
- [10. 언어와 의존성 선택 근거](#10-언어와-의존성-선택-근거)
- [11. 윤리와 안전](#11-윤리와-안전)
- [12. 위험, 한계, 타당성 위협](#12-위험-한계-타당성-위협)
- [13. 로드맵](#13-로드맵)
- [14. 사실 확인 로그](#14-사실-확인-로그)
- [15. 열린 질문과 결정 사항](#15-열린-질문과-결정-사항)
- [16. 변경 이력](#16-변경-이력)

---

## 0. 한 줄 요약

CIS AWS Foundations Benchmark의 각 권고 항목(requirement)을 두 가지로 표현한다. 하나는 **IaC 정적 정책 테스트(OPA/Conftest)**이고, 다른 하나는 **에뮬레이터 배포 후 런타임 테스트**다. 이 위에서 실제 AWS 계정 없이 **어디까지 자동 검증할 수 있는지** 측정한다. 그 측정을 **얼마나 믿을 수 있는지**는 정답 픽스처(준수 구성과 위반 변이체)로 검증한다. 같은 조건에서 Checkov·Prowler 등 공개 도구와도 비교한다.

## 1. 배경과 동기

- CIS AWS Foundations Benchmark는 AWS 계정 보안 기준선으로 널리 쓰인다. AWS Security Hub CSPM, Prowler 같은 도구가 이 기준에 대응하는 검사를 제공한다 ✅(§4.2).
  - 그런데 도구마다 "지원한다"고 주장하는 항목의 범위가 다르다.
  - 그 주장이 실제로 위반을 잡아내는지, 공개적으로 재현할 수 있게 검증한 자료는 찾지 못했다 🔶(2026-11-29 1차 문헌 조사 기준, §4.3. 상위 학회의 스캐너 정밀도·재현율 비교와 CIS AWS 자동 검증 연구를 찾지 못함).
- 같은 벤치마크 안에서도 항목마다 검증 방법이 다르다.
  - IaC 선언만 보고 판정할 수 있는 항목이 있다. 예: S3 Block Public Access 설정.
  - 배포된 상태를 API로 봐야 하는 항목이 있다. 예: 기본 보안 그룹 규칙.
  - 실제 계정에서만 볼 수 있는 항목이 있다. 예: root 사용자 MFA, 자격 증명 보고서.
  - 사람이 절차를 검토해야 하는 항목이 있다. 예: 연락처 정보 유지.

  이 구분을 항목별로 명시하고 수치로 낸 공개 자료는 1차 문헌 조사에서 찾지 못했다 🔶(§4.3).
- 보안 기준선 테스트를 실제 계정 없이 돌릴 수 있으면 두 가지 이점이 있다. CI에서 변경 때마다 검증할 수 있고, 실데이터를 노출하지 않고 누구나 재현할 수 있다. 하지만 에뮬레이터가 실제 AWS와 다르게 동작하면 테스트 결과가 거짓 안심을 준다. 그래서 **에뮬레이터 충실도(fidelity)**를 지표로 다룬다. 단, 실계정과 비교하지 않는 한, 측정할 수 있는 것은 "에뮬레이터 간 합의"까지다(§6.3, §12).
- **외부 환경 변화(중요)**: 원래 계획의 핵심 도구인 LocalStack의 배포 방식이 바뀌었다.
  - 무계정 Community 배포판의 GitHub 저장소는 아카이브 상태다(마지막 push 2026-03-23) ✅ GitHub API.
  - 2026-03-23 릴리스(v2026.03)부터는 실행할 때 auth token(계정)이 필요하다 ✅ 공식 블로그·changelog.
  - 무료 Hobby 플랜은 비상업 용도로 제한된다 ✅ 공식 라이선스 문서·이용약관.

  그래서 "계정 없이 재현"이라는 목표를 지키려면 에뮬레이터 전략을 다시 짜야 한다(§7.3, §12).

## 2. 연구 질문 (Research Questions)

| ID | 질문 | 핵심 지표(§6) |
|---|---|---|
| **RQ1 자동화 가능 범위** | CIS 항목을 네 경로로 나눌 때 각 경로로 검증할 수 있는 비율은 몇 %인가? (a) IaC 선언 검사 (b) 계정 없는 에뮬레이터 런타임 (c) 실제 계정에서만 (d) 수동으로만 | Declarative Coverage, RAC(엄격/완화, 시간 항목 포함/제외), 분류 분포 |
| **RQ2 테스트 정확도** | 작성한 정책과 런타임 테스트가 위반 구성은 잡아내고, 준수 구성은 통과시키는가? | Violation Detection Recall(VDR), FPR, Abstain, Validated Coverage |
| **RQ3 에뮬레이터 합의와 지원 범위** | 구현 계보가 서로 독립인 에뮬레이터들이 같은 판정을 내는가? 지원하지 않거나 다르게 동작하는 API는 무엇인가? | Deploy Success, Attribute Support, 계보별 Inter-backend Agreement와 κ, Comparable Rate, (선택) Real-AWS Agreement |
| **RQ4 도구 비교** | 실행 가능한 도구가 **검증 가능한 항목 범위(Q_v) 안에서** 주장하는 커버리지 중 실제로 검증된 비율은 얼마인가? | Claim Precision / Claim Gap(실행 도구만), 도구별 VDR/FPR, 문서상 주장 커버리지 비교(Security Hub) |
| **RQ5 선언 vs 런타임** (v0.5) | 정적 검사와 런타임 검사는 어디서 엇갈리는가? IaC 밖에서 생긴 변경(drift)을 정적 검사가 얼마나 놓치는가? | Static–Runtime Agreement, Drift Detection Rate |

### 2.1 가설 (사전 등록)

v0.1 시작 시점에 아래 가설과 판정 기준을 서명된 태그 커밋(`prereg-v0.1`)으로 고정한다. 결과를 본 뒤에는 바꾸지 않는다. 바꿔야 하면 바꾼 이유와 함께 별도 가설로 추가한다. 판정은 모두 §6.6의 95% 신뢰구간(CI)을 기준으로 한다.

- **H1 (자동화 범위)**: v7.0.0 항목에 대해 두 가지를 예측한다.
  - (a) **RAC_strict, 시간 항목 제외**의 점추정이 **[0.30, 0.55]** 구간에 들어간다.
  - (b) CIS가 "Manual"로 표기한 항목 중 **10개 이상**이 이 프로젝트 기준으로 `E` 또는 `S-state`로 분류된다. 주된 후보는 Monitoring 섹션의 메트릭 필터·경보 구성 항목이다.

  근거: Prowler 메타데이터상 Automated는 34/70이다 ✅. 여기서 실계정 전용(root, 자격 증명 보고서, Organizations 등)과 시간 의존 항목이 빠지고, Manual 중 구성 존재 여부로 판정할 수 있는 항목이 더해진다. (a)는 점추정이 구간 밖이면 기각하고, (b)는 9개 이하면 기각한다.
- **H2 (주장과 검증의 차이)**: 실행 가능한 런타임 도구 t(Prowler)에 대해, 해당 백엔드가 판정에 필요한 속성을 지원하는 검증 가능 집합 Q_{v,b}(§6.2)에서 **Claim Gap_t ≥ 0.10이고 95% CI 하한 > 0**이다. 차이는 주로 부분 검사 때문에 생긴다고 예측한다(조건 일부만 확인, 다중 리전 조건을 단일 리전에서만 확인). Security Hub와 Checkov는 H2 대상이 아니다(§6.2).
- **H3 (drift)**: G3 drift 변이체에서 정적 검사의 Drift Detection Rate ≤ **0.05**이고, 런타임 검사(ours-runtime)는 지원 범위 안에서 ≥ **0.80**이다.
- **H4 (에뮬레이터 합의)**: **독립 계보 쌍**(§7.3)의 판정 일치율은 서비스마다 다르다. "관리형 보안 서비스" 성격의 API(CloudTrail, Config, Security Hub, Access Analyzer)의 κ는 핵심 리소스 API(S3, IAM, EC2 VPC)의 κ보다 **0.2 이상 낮다**. ⚠️ 사전 근거가 약한 예측이다. 이 가설은 공유 구현 쌍(LocalStack 4.14.0과 Moto)이 아니라 독립 계보 쌍으로만 검정한다.

## 3. 범위와 비범위

### 3.1 범위 (In scope)

- **기준 문서**: CIS Amazon Web Services Foundations Benchmark.
  - 기본 대상 버전은 **v7.0.0(잠정)**이다(§4.1 버전 선택).
  - Security Hub와 비교하려고 **v5.0.0 대응표(crosswalk)**를 함께 둔다.
- **IaC**: OpenTofu/Terraform HCL. 분석 입력은 `plan` JSON(`show -json`)이다. CloudFormation은 v0.6 이후 후보다.
- **정적 검사**: Rego 정책(OPA)을 Conftest 실행기로 돌린다.
- **런타임 검사**: 에뮬레이터에 apply한 뒤 AWS API로 상태를 조회하는 테스트(pytest + boto3, §10).
- **에뮬레이터 백엔드(복수, 계보 구분)**: 자세한 구성은 §7.3에 있다.
  - LocalStack Community 마지막 무계정 버전(digest 고정 + 소스 빌드 경로)
  - Moto server
  - Floci(독립 계보, 엄격 기준의 필수 후보)
  - (선택) 현행 LocalStack(auth token 필요)
- **비교 도구**
  - Checkov: 정확도만 비교한다.
  - (선택) Trivy misconfiguration 스캔
  - Prowler: `AWS_ENDPOINT_URL` 경로로 에뮬레이터를 대상으로 실행한다. 🔶 부분 확인.
  - Security Hub CSPM: 계정이 필요하므로 **문서상 매핑만** 비교한다.
- **정답 데이터**: 이 프로젝트가 직접 작성한 Terraform 픽스처. 준수 기준선, 항목별 위반 변이체, drift 변이체로 구성한다.

### 3.2 비범위 (Out of scope)

- 실제 AWS 계정 스캔을 기본 실험으로 하는 것. 실제 계정 보정 실험(§7.5 E6)은 **본인 소유의 격리된 샌드박스 계정에서, 사용자가 명시적으로 켤 때만** 한다. CI에서는 절대 실행하지 않는다.
  - v0.3부터 **사용자 도구**로서의 계정 점검(`abt scan account`)은 범위 안이다. 사용자가 자기 자격 증명으로 자기 계정을 **읽기 전용**으로 점검하는 기능이며(§11-10), 연구 실험(측정)과는 분리한다. 이 프로젝트가 실제 계정으로 검증하지는 않는다.
- 운영용 정책 라이브러리 제공. 이 저장소의 정책은 연구용 기준선이다.
- CIS 외 프레임워크(AWS FSBP, NIST 800-53, PCI DSS, ISO 27001) 평가. 대응표 링크만 둔다(v1.0 이후 검토).
- 다중 계정·AWS Organizations 구조 자체의 에뮬레이션. 해당 항목은 "실제 계정 전용"으로 분류만 한다.
- 탐지·모니터링 경보가 실제로 울리는지 시험하는 것(예: CloudWatch 경보 → SNS 전달까지의 종단 간 동작). 메트릭 필터와 경보 **구성의 존재 여부**까지만 검사한다.
- 상용 CSPM 도구 비교(라이선스와 계정 문제).
- CIS Benchmark 본문(설명, 근거, 감사 절차, 교정 절차) 재배포. §4.4 참조.
- **LLM을 판정기나 매퍼로 쓰는 것.** 이 프로젝트의 모든 판정은 결정론적인 정책과 테스트가 낸다. 작성 보조로 LLM을 쓰는 경우는 §3.4의 규칙을 따른다.

### 3.3 클린룸 원칙

- 공개 표준(CIS 공개 PDF, AWS 공개 문서), 공개 도구, 일반 지식만 사용한다.
- 특정 조직의 내부 정책, 비공개 IaC, 비공개 스캔 결과는 참조하지 않는다. 기여 가이드(CONTRIBUTING, v0.1)에 같은 원칙을 적고, 기여자에게 확인을 받는다.
- 외부 도구의 정책 코드(Checkov·Prowler 검사 구현)는 **비교 대상**이다. 그 코드를 복사해서 이 프로젝트 정책을 만들지 않는다. 이 프로젝트 정책은 CIS 항목 정의와 AWS API 문서만 보고 작성한다(순환성 위험, §12).

### 3.4 생성 AI 보조 작성 정책

**사용 사실 공개**: 이 설계 문서의 초안과 검토 반영본은 LLM(Anthropic Claude, Claude Code 환경, 2026-11-29)의 보조를 받아 작성했다. 사실 관계는 §14의 1차 출처로 확인했다.

앞으로 정책(Rego), 런타임 테스트, 픽스처, G0 카탈로그를 작성할 때 LLM 보조를 쓰면 아래 규칙을 지킨다.

1. **기록**: 사용 사실과 모델 ID·날짜를 `docs/ai-use.md`에 커밋 단위로 남긴다. 처음에는 커밋 트레일러(`AI-Assisted:`)로 기록했지만, 소유자 규칙(2026-11-29부터 커밋 트레일러를 넣지 않음)에 따라 파일 기록으로 바꿨다. 트레일러가 없던 첫 두 커밋도 이 파일에 소급 기록했다(구현 검토 m-09). 판정 결과에는 LLM 호출이 들어가지 않으므로, 실험 재현성은 모델 버전에 영향을 받지 않는다.
2. **CIS 문구 유입 검사**: CI에서 저장소 텍스트와 CIS 문구의 n-gram 중복을 검사한다. 비교 기준은 사용자 로컬에만 둔 CIS PDF 추출본, 또는 고정 버전 Prowler 매핑의 CIS 필드다. 연속 12단어 이상 일치하면 실패로 처리한다(임계값은 v0.1에 보정). 비교 기준 텍스트는 저장소에 넣지 않는다.
3. **도구 코드 유사도 검사**: 이 프로젝트 정책이 Checkov·Prowler 검사 구현과 구조적으로 겹치는지 검사한다(토큰 단위 유사도, 도구는 v0.1에 선정). 임계값을 넘으면 사람이 검토한다. LLM이 해당 도구 코드를 학습했을 가능성이 있다. 그래서 이 검사로 §3.3 원칙이 의도와 달리 깨지지 않았는지 확인한다.
4. **사람의 최종 확정**: 픽스처의 기대 판정(`expected.yaml`)과 G0 분류(`class`)는 반드시 사람이 확정한다. LLM 제안을 그대로 커밋하지 않는다.
5. 위 검사의 결과를 결과 보고서의 타당성 위협 절에 함께 보고한다.

**LLM 보조 작성 비용 추정 (추정치)**

LLM은 판정 경로에 없으므로 이 비용은 실험 재현 비용에 들어가지 않는다. 작성 보조를 API로 쓸 때의 예산을 잡기 위한 표다.

- 단가: Anthropic 공식 요금 문서(`platform.claude.com/docs/en/about-claude/pricing`), 조회일 2026-11-29 ✅. 기본 입력/출력 단가(USD/100만 토큰)는 Claude Opus 5.5 $4/$20, Claude Sonnet 5.5 $2/$10, Claude Haiku 5.5 $0.10/$0.50(프롬프트 10만 토큰 이하)이다. Batch API는 입력·출력 모두 50% 할인이다 ✅. 같은 문서가 최신 요금은 `claude.com/pricing`을 보라고 하는데, 그 페이지와는 대조하지 않았다 🔶.
- 가정: 호출 수는 v1.0까지의 전체 작성량(약 70항목, 픽스처 약 350개)에서 잡았다. 토큰 수는 작업당 참조 자료(AWS API 문서 발췌, 기존 정책, 스키마)를 넣는다고 본 값이다. 캐시와 Batch 할인은 넣지 않았다.
- **파일럿 측정 후 갱신한다.** v0.1에서 실제 사용량(요청별 usage 기록)으로 호출당 토큰과 호출 수를 다시 잡는다. 에이전트형 도구는 맥락을 반복해서 읽어 입력 토큰이 이 가정보다 몇 배 많을 수 있다. 반대로 캐시 읽기(Opus·Sonnet 5.5는 기본 입력 단가의 0.05배)를 쓰면 줄어든다.

| 작업 | 호출 수 | 호출당 입력/출력 토큰 | Opus 5.5 | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|---|---|
| G0 분류 초안 | 70 | 6,000 / 1,500 | $3.78 | $1.89 | $0.09 |
| Rego 정책·`opa test` 초안(항목당 3회) | 210 | 15,000 / 4,000 | $29.40 | $14.70 | $0.73 |
| 런타임 테스트 초안(항목당 3회) | 150 | 15,000 / 4,000 | $21.00 | $10.50 | $0.53 |
| 픽스처 HCL 초안(픽스처당 2회) | 700 | 10,000 / 3,000 | $70.00 | $35.00 | $1.75 |
| 문서·검토 보조 | 100 | 40,000 / 4,000 | $24.00 | $12.00 | $0.60 |
| **합계** | 1,230 | 입력 1,682만 / 출력 404.5만 | **$148.18** | **$74.09** | **$3.70** |

계산식은 `호출 수 × (입력 토큰 × 입력 단가 + 출력 토큰 × 출력 단가) / 10⁶`이다. 모델 선택은 비용보다 §3.4-4의 사람 확정 부담에 더 크게 좌우된다. 그래서 이 표는 상한 예산을 잡는 용도로만 쓴다.

## 4. 표준, 도구, 데이터와 라이선스

### 4.1 기준 표준

| 항목 | 출처 | 라이선스/조건 | 확인 | 비고 |
|---|---|---|---|---|
| CIS AWS Foundations Benchmark | cisecurity.org/benchmark/amazon_web_services | 벤치마크 페이지에는 "freely available in PDF format for non-commercial use"라고 적혀 있다 ✅. 약관 목차 페이지의 "CIS Benchmarks (Free PDF Use) – Creative Commons License" 링크는 **CC BY-NC-SA 4.0** legalcode를 가리킨다 ✅ | ✅ (링크 대상 기준. 별도 본문 조항은 없음) | 최신 버전 표시는 **7.1.0** ✅. 발표 시기: 7.0.0은 CIS 2026-04 월간 업데이트, 7.1.0은 2026-11 월간 업데이트의 "지난달 갱신" 목록에 있다 ✅. 그래서 각각 2026-03, 2026-10 발표로 보인다(정확한 날짜는 게시물에 없음 🔶). 현재 버전 PDF는 등록 양식(이름·소속·이메일 등)을 내면 받는다. 로그인 요구는 표시되지 않는다 ✅(양식은 제출하지 않음). 과거 버전은 "archived CIS Benchmarks in Workbench"로 안내되고, WorkBench 페이지는 로그인으로 넘어간다 ✅. `/unsupported-cis-benchmarks`에는 AWS가 없다 ✅. 따라서 7.0.0 PDF는 **WorkBench 로그인으로만** 받을 수 있는 것으로 보인다 🔶(무료 계정으로 되는지는 ⚠️, v0.1 첫 주에 계정을 만들어 확인) |
| CIS v7.0.0 항목 구성 | Prowler `cis_7.0_aws.json@5.53.0` | Prowler 저장소는 Apache-2.0. **파일에 CIS 본문이 들어 있다**(§4.4-2) ✅ / 그 본문의 권리는 ⚖️ | ✅ Prowler 메타데이터 / CIS 원문 대조 ⚠️ | 70개 항목. 섹션별로 2 IAM 26, 3 Storage 9, 4 Logging 10, 5 Monitoring 16, 6 Networking 9. Automated 34 / Manual 36. `Checks`가 빈 항목은 2.1.2, 2.1.3, 2.1.4, 6.8이다 ✅. 번호가 2부터 시작한다(6.0 매핑도 같음). 제3자 감사 파일 목록(Tenable)도 1.x 번호가 없다 ✅. 섹션 1이 서론 같은 비권고 절인지는 공개 1차 출처로 확인되지 않았다 ⚠️(PDF 목차로 v0.1에서 확인) |
| CIS v5.0.0 항목 구성 | Prowler `cis_5.0_aws.json@5.53.0` | 위와 같음 | ✅ Prowler 메타데이터 | 63개 항목, 섹션 1~5. Automated 35 / Manual 28 |
| AWS Security Hub CSPM CIS 표준 | docs.aws.amazon.com/securityhub/.../cis-aws-foundations-benchmark.html | AWS 문서 | ✅ | 지원 버전은 5.0.0, 3.0.0, 1.4.0, 1.2.0이다. v5.0.0 표준의 컨트롤은 40개다. CloudWatch.1~14는 v5.0.0에서 "Not supported – manual check"다. S3.22/S3.23은 대응표에 v5.0.0 항목 번호가 없다. v5.0.0 Level 1·2 CIS 인증을 받았다. v5.0.0 지원은 **2025-10-16** 발표 ✅(AWS What's New) |
| AWS Config 적합성 팩 "Operational Best Practices for CIS" | docs.aws.amazon.com/config, `awslabs/aws-config-rules` | AWS 문서 | ✅ | 문서의 샘플 템플릿 목록에는 **v1.4 Level 1·2만** 있다. awslabs 저장소에는 v1.3과 버전 없는 파일이 더 있다. 최신 CIS(5.0 이후)에 대응하는 팩은 없다 ✅. 그래서 RQ4 비교 대상에서 빼고 참고로만 둔다 |

**버전 선택**: 기본 대상은 v7.0.0(잠정)이다.
1. 공개 도구(Prowler)에 항목 번호 매핑이 이미 있어 RQ4 비교를 할 수 있다 ✅.
2. 7.1.0은 CIS 페이지에서 최신으로 확인했다 ✅. CIS 2026-11 월간 업데이트가 밝힌 변경 요지는 세 가지다 ✅: "Expanded AWS Organizations and IAM coverage", "Enhanced access and credential management guidance", "New section dedicated to AWS Bedrock security and governance". 항목 단위 변경 목록은 PDF 안의 changelog에 있다고만 적혀 있어 확인하지 못했다 ⚠️(PDF 입수 후 v0.1에서 확인). Bedrock 섹션은 무계정 에뮬레이터 지원이 불확실하므로, 7.1.0을 채택해도 그 섹션은 `R` 후보로 따로 본다.
3. Security Hub는 5.0.0까지만 지원한다 ✅(2026-11-29 재확인. 6.x·7.x 지원 발표 없음). 그래서 5.0.0 crosswalk를 따로 둔다.

**결정 규칙(v0.1 첫 작업)**: 아래 조건 중 하나라도 해당하면 7.1.0을 채택한다. 결정 근거는 `specs/cis/VERSION`에 기록한다.
- (a) 7.0.0 PDF를 정상 경로(아카이브)로 구할 수 없다. 현재 확인 상태: 과거 버전은 WorkBench 로그인 뒤에만 있다 🔶. 무료 계정으로 받을 수 있으면 (a)는 해당하지 않는다.
- (b) 7.1.0의 변경 항목이 전체의 10% 미만이다.
- (c) Prowler가 7.1 매핑을 내놓았다.

7.1.0을 채택하면 Prowler 비교는 대응하는 7.0 항목으로 crosswalk한다.

### 4.2 도구

확인일은 2026-11-29다. "최신"은 GitHub latest release 기준이다. 라이선스 열은 **LICENSE 원문 기준**으로 적고, GitHub API의 `spdx_id`가 다르면 함께 적는다.

| 도구 | 저장소 | 라이선스 | 최신 버전 | 상태 | 용도 |
|---|---|---|---|---|---|
| OPA | `open-policy-agent/opa` | Apache-2.0 ✅ | v1.23.0 (2026-11-26) ✅ | 활성 | Rego 정책 평가 엔진 |
| Conftest | `open-policy-agent/conftest` | Apache-2.0 ✅ (원문. API는 NOASSERTION) | v0.71.1 (2026-10-06) ✅ | 활성 | plan JSON에 Rego 정책 실행 |
| OpenTofu | `opentofu/opentofu` | MPL-2.0 ✅ | v1.13.10 (2026-11-23) ✅ | 활성 | **기본 IaC 실행기** |
| Terraform | `hashicorp/terraform` | BUSL-1.1(1.6.0 이후) ✅ (원문. API는 NOASSERTION) | v1.17.2 (2026-11-11) ✅ | 활성 | 선택 실행기(호환성 확인용) |
| Terraform AWS Provider | `hashicorp/terraform-provider-aws` | MPL-2.0 ✅ | v6.74.0 (2026-11-23) ✅ | 활성 | OpenTofu/Terraform 공용 provider |
| terraform-local (tflocal) | `localstack/terraform-local` | Apache-2.0 ✅ | 릴리스 없음 | **아카이브됨** ✅ | 사용하지 않음. endpoint 설정을 직접 생성한다 |
| Terratest | `gruntwork-io/terratest` | Apache-2.0 ✅ | `modules/core/v2.0.0` (2026-09-23) ✅ | 활성 | 비교 검토 후 기본으로 채택하지 않음(§10). 모듈 구조 변경은 ⚠️ |
| LocalStack (Community, 구 저장소) | `localstack/localstack` | Apache-2.0 ✅ (LICENSE.txt 원문. API는 NOASSERTION) | v4.14.0 (2026-02-26) ✅ | **아카이브됨(마지막 push 2026-03-23)** ✅ | 백엔드 A. **`moto-ext[all]>=5.1.22`에 의존한다** ✅(v4.14.0 `pyproject.toml`). Dockerfile이 설치하는 잠금 파일은 `moto-ext==5.1.24`다 ✅(`requirements-runtime.txt`). 그래서 Moto와 독립적이지 않다. 서비스별 위임 범위는 §7.3 표 ✅. **CloudTrail, Security Hub, Access Analyzer, RDS, EFS, Organizations는 Community 4.14.0에 provider가 없다** ✅(`services/providers.py`) |
| LocalStack for AWS (현행 단일 이미지) | Docker Hub `localstack/localstack` | 2026-03-23 시행 이용약관 적용 ✅. 수정·재배포 금지, 비상업 조건 | 2026.11.1 (2026-11-27) ✅ | 활성, **auth token 필요** ✅ | 백엔드 D(선택). 재현성 필수 경로에서 뺀다 |
| Moto | `getmoto/moto` | Apache-2.0 ✅ | 5.2.6 (2026-11-23) ✅ | 활성 | 백엔드 B. server mode 내부 API에는 `/moto-api/reset`, `/moto-api/seed`가 있고, **시계 조작 endpoint는 없다** ✅ |
| Floci | `floci-io/floci` | MIT ✅ | 2.5.0 (2026-11-15) ✅ | 활성, 2026-02 생성(신생) ✅ | 백엔드 C. **Java로 구현한 별도 코드베이스**다 ✅(주 언어 Java, `pom.xml`에 Moto·LocalStack 의존 없음. Moto 이름은 동작 비교 주석에만 나온다). README: "No account. No auth token. No feature gates." ✅. 문서·핸들러 기준 지원 서비스는 §7.3 표 ✅. 실제 AWS와 같은 동작인지는 ⚠️(v0.2 측정) |
| LocalEmu | `localemu/localemu` | Apache-2.0 ✅ (LICENSE 원문, Atlassian 저작권 표기 포함. API는 NOASSERTION) | v1.4.0 (2026-11-06) ✅ | 활성. GitHub 포크는 아님(`fork: false`). 저작권 표기로 보아 **LocalStack 코드에서 파생**됐다 ✅ | 사용하지 않음(v0.x). LocalStack 계보라 독립 백엔드가 되지 않는다. 대체 후보로만 기록 |
| Checkov | `bridgecrewio/checkov` | Apache-2.0 ✅ | 3.4.11 (2026-11-25) ✅ | 활성 | 정적 비교 기준선(정확도만). 3.4.11 소스에 CIS AWS 매핑이 없다 ✅("CIS" 단어 일치는 모두 Kubernetes 검사 주석. `check.benchmarks` 기본값은 `{}`). `benchmarks`는 **API 키(`BC_API_KEY`/`--bc-api-key`)가 있을 때만** 플랫폼에서 받아온다 ✅(`policy_metadata_integration.py` 84행, `platform_integration.py` 993–1001행). 키 없는 공개 경로는 `guideline`과 `id`만 받는다 ✅. 문서는 CIS AWS 준수 검사를 한다고 적지만 오픈소스판 코드로는 뒷받침되지 않는다 |
| Prowler | `prowler-cloud/prowler` | Apache-2.0 ✅ | 5.53.0 (2026-11-27) ✅ | 활성 | 런타임 비교 기준선. CIS 1.4~7.0 매핑 파일이 있고 7.1은 없다 ✅(5.53.0과 2026-11-27 master). `AWS_ENDPOINT_URL`을 STS 클라이언트에 명시적으로 넘긴다 ✅. 다른 클라이언트(리전별 클라이언트, `describe_regions`, 서비스 기반 클래스)는 `endpoint_url`을 지정하지 않는다 ✅. 그래서 botocore의 전역 환경 변수 처리(botocore 1.31.0부터, Prowler는 1.40.61 고정)로 같은 endpoint를 따른다 ✅(코드 판독). 후보 리전은 내장 `aws_regions_by_service.json`과 `describe_regions` 결과의 교집합이다 ✅. 실제 실행 동작은 🔶(v0.3) |
| Trivy | `aquasecurity/trivy` | Apache-2.0 ✅ | v0.76.2 (2026-11-05) ✅ | 활성 | 선택 정적 기준선 |
| cfn-guard | `aws-cloudformation/cloudformation-guard` | Apache-2.0 ✅ | 3.4.0 ✅ | 활성 | CloudFormation으로 확장할 때의 후보 |
| Cloud Custodian | `cloud-custodian/cloud-custodian` | Apache-2.0 ✅ | 0.9.53.0 ✅ | 활성 | 관련 도구(v1.0 이후 비교 후보) |
| Steampipe AWS Compliance mod | `turbot/steampipe-mod-aws-compliance` | Apache-2.0 ✅ | — | 활성 | 관련 도구(참고) |
| ScoutSuite | `nccgroup/ScoutSuite` | GPL-2.0 ✅ | 5.14.0 (2024-05) ✅ | 활동 적음 | 참고만. 의존성으로 쓰지 않음 |
| Terrascan | `tenable/terrascan` | Apache-2.0 ✅ | v1.19.9 ✅ | **아카이브됨** ✅ | 사용하지 않음 |

### 4.3 선행 연구와 관련 자료

- 도구 쪽 대응표: Security Hub CIS 컨트롤 대응표 ✅, Prowler compliance JSON ✅. AWS Config 적합성 팩은 CIS v1.4까지만 있어 참고로만 둔다 ✅. 이 대응표들을 RQ4의 "주장된 커버리지(Claimed)" 출처로 쓴다. Checkov는 오픈소스판에서 도구 자체의 주장을 확인할 수 없어 제외한다(§6.2).
- 학술 선행 연구: 2026-11-29에 1차 조사했다. **확인하지 않은 논문은 인용하지 않는다.** 아래 논문은 모두 DOI(Crossref 메타데이터) 또는 arXiv 초록 페이지에서 제목·저자·발표처를 확인했다 ✅. "관련성" 열은 초록 기준 요약이며 본문 정독은 v0.1에서 한다 🔶. arXiv 논문은 조회일 기준 심사 중이거나 게재 여부를 확인하지 않은 사전 공개본이다.

| 주제 | 문헌 | 식별자 | 이 프로젝트와의 관련성 |
|---|---|---|---|
| IaC security smell | A. Rahman, C. Parnin, L. Williams. "The Seven Sins: Security Smells in Infrastructure as Code Scripts." ICSE 2019 | DOI 10.1109/ICSE.2019.00033 | IaC 보안 결함 분류의 출발점. G2 변이 연산자의 분류 근거 |
| IaC security smell | A. Rahman, M. R. Rahman, C. Parnin, L. Williams. "Security Smells in Ansible and Chef Scripts: A Replication Study." ACM TOSEM 30(1), 2021 | DOI 10.1145/3408897 | smell 분류가 다른 IaC 언어로 옮겨지는지 확인한 재현 연구 |
| IaC security smell | N. Saavedra, J. F. Ferreira. "GLITCH: Automated Polyglot Security Smell Detection in Infrastructure as Code." ASE 2022 | DOI 10.1145/3551349.3556945 | 공통 중간 표현 위에서 검사를 한 번만 쓰는 방식. plan JSON 위 Rego 검사와 같은 발상 |
| IaC security smell | R. Opdebeeck, A. Zerouali, C. De Roover. "Control and Data Flow in Security Smell Detection for Infrastructure as Code: Is It Worth the Effort?" MSR 2023 | DOI 10.1109/MSR59073.2023.00079 | 데이터 흐름을 고려한 검사의 정밀도 이득. 값이 해석된 plan JSON 검사와 소스 패턴 검사의 차이를 해석할 때 참고 |
| 도구 비교 | P. R. R. Konala, V. Kumar, D. Bainbridge. "SoK: Static Configuration Analysis in Infrastructure as Code Scripts." IEEE CSR 2023 | DOI 10.1109/CSR57506.2023.10224925 | IaC 정적 분석 도구 정리 |
| 도구 비교 | H. Roe, M. Gogate, K. Dashtipour. "Multicloud Security Assessment: A Benchmark Study of Infrastructure as Code Scanners." ICCK Trans. Inf. Secur. Cryptogr., 2026 | DOI 10.62762/tisc.2026.777114 | IaC 스캐너를 여러 클라우드에서 비교한 연구. 발표처의 심사 수준을 확인하지 않아 주의해서 인용 |
| 도구 비교 | M. Chiari, M. De Pascalis, M. Pradella. "Static Analysis of Infrastructure as Code: a Survey." 2022 | arXiv:2206.10344 | IaC 정적 분석 기법과 결함 범주 조사 |
| policy-as-code | C. Önal, I. Kumara, F. Scaramuzza, M. Tonnarelli. "Policy-as-Code in the Wild: A Taxonomy and Dataset for Open Policy Agent from Github." IEEE SANER Companion 2026 | DOI 10.1109/SANER-C67878.2026.00038 | 공개 Rego 정책 분류와 데이터셋. policy-as-code 학술 연구가 적다는 점을 지적 |
| compliance-as-code | J. Ruohonen, E. A. Tuli, H. Morita. "Compliance as Code: A Study of Linux Distributions and Beyond." 2026 | arXiv:2603.01520 | 준수 규칙 집합의 커버리지 측정 방법. RQ1 측정 설계 참고 |
| 클라우드 구성 보안 | F. Minna, F. Massacci, K. Tuma. "Towards a Security Stress-Test for Cloud Configurations." 2022 | arXiv:2205.14498 | CIS 수준 모범 사례를 넘는 클라우드 구성 보안 모델링 |
| 배포 없는 IaC 테스트 | D. Sokolowski, D. Spielmann, G. Salvaneschi. "Automated Infrastructure as Code Program Testing." IEEE TSE 50(6), 2024 | DOI 10.1109/TSE.2024.3393070 | 모의 클라우드 자원으로 배포 없이 IaC 프로그램을 시험(ProTI). "계정 없는 검증"에 가장 가까운 동료 심사 연구 |
| 정적 vs 배포 | Y. Qiu, P. T. J. Kon, R. Beckett, A. Chen. "Unearthing Semantic Checks for Cloud Infrastructure-as-Code Programs." SOSP 2024 | DOI 10.1145/3694715.3695974 | 정적 검사를 통과한 Terraform이 배포에서 실패하는 사례. 정적과 런타임을 나누는 근거(RQ5) |
| 에뮬레이터 | A. Bhatnagar, Z. Yang, S. McClure, Y. Qiu, S. Ratnasamy, A. Chen. "Automated Synthesis of Cloud Emulators." 2026 | arXiv:2608.23842 | LocalStack 같은 에뮬레이터를 API 수준 모의로 보고 수작업 구현 비용을 다룸. 충실도 논의의 가장 가까운 선행 연구 |
| 변이 분석 | T. Mouelhi, Y. Le Traon, B. Baudry. "Mutation Analysis for Security Tests Qualification." TAICPART-MUTATION 2007 | DOI 10.1109/TAIC.PART.2007.21 | 보안 정책 변이로 보안 테스트의 품질을 평가. G2 위반 변이체의 개념적 근거 |
| drift | Z. Yang, H. Guan, V. Nicolet, B. Paulsen, J. Dodds, D. Kroening, A. Chen. "Automated Cloud Infrastructure-as-Code Reconciliation with AI Agents." 2025 | arXiv:2510.20211 | IaC 밖 변경(콘솔·CLI·SDK)과 IaC의 불일치 해소. G3 drift 시나리오 참고 |

  조사에서 **찾지 못한 것**(이 프로젝트가 기여할 수 있는 공백):
  1. Terraform·IaC에 변이 분석을 적용한 연구. 2007년 보안 정책 변이 연구 외에는 찾지 못했다.
  2. 상위 소프트웨어공학 학회에서 Checkov·tfsec·KICS 같은 스캐너를 정답 레이블 데이터로 정밀도·재현율 비교한 연구.
  3. CIS AWS Foundations 자동 검증을 다룬 동료 심사 연구.
  4. LocalStack·Moto 충실도를 측정한 동료 심사 연구.
  5. IaC drift 탐지의 동료 심사 연구(사전 공개본과 데모 논문만 있음).

  이 목록은 1차 조사 결과다. 검색 범위는 Crossref, arXiv, Semantic Scholar, 출판사 페이지였고, dblp는 자동 접근이 막혀 쓰지 못했다. 그래서 "없다"고 단정하지 않는다 🔶. v0.1에서 dblp와 ACM DL 수동 검색으로 보강하고, 사전 공개본의 게재 여부를 다시 확인한다.

### 4.4 라이선스 준수 정책

1. **CIS 본문은 재배포하지 않는다.** CIS PDF는 CC BY-NC-SA 4.0이다 ✅. NC(비상업)·SA(동일조건변경허락) 조건이 MIT와 섞이지 않게 해야 한다 ⚖️. 그래서 저장소에는 아래만 둔다.
   - 항목 번호(예: `2.4`)
   - 이 프로젝트가 **직접 쓴 짧은 요약 제목**(CIS 문구를 옮기지 않음)
   - 판정 조건의 **기술적 서술**(AWS API 필드 기준)
   - 출처 링크

   설명, 근거(rationale), 감사·교정 절차 문구는 복사하지 않는다. 항목 번호와 사실(어떤 설정 값을 요구하는지)만 쓰는 것이 허용되는지는 해석이 필요하다 ⚖️. 보수적으로 운영한다. 유입 방지 검사는 §3.4-2에 있다.
2. **Prowler 매핑 파일에는 CIS 본문이 들어 있다** ✅. 각 항목의 `Attributes`에 `Description`, `RationaleStatement`, `ImpactStatement`, `RemediationProcedure`, `AuditProcedure`, `AdditionalInformation`, `References`, `DefaultValue` 필드가 있다(`cis_7.0_aws.json@5.53.0` 직접 확인). Prowler의 CIS compliance CSV 출력에도 이 필드가 실린다 ✅(`lib/outputs/compliance/cis/models.py@5.53.0`의 `AWSCISModel`: `Requirements_Attributes_RationaleStatement`, `..._RemediationProcedure`, `..._AuditProcedure` 등). CIS AWS 매핑에는 OCSF용 `Outputs` 설정이 없어 compliance 출력은 CSV 경로로만 나오는 것으로 보인다 🔶. 그래서 아래처럼 다룬다.
   - 매핑 파일을 저장소에 복사하지 않는다. 고정 버전에서 실행할 때 내려받는다(§9).
   - runner가 도구 출력을 정규화할 때 **허용 필드 목록(whitelist)**에 있는 필드만 남긴다(§8.1). 나머지는 버린다. 원본 도구 출력은 `.work/`(gitignore)에만 두고 공개 결과로 승격하지 않는다.
   - `releases/`로 승격하기 전에 CI가 §3.4-2의 CIS 문구 검사를 통과해야 한다.
3. **컨테이너 이미지**
   - 이미지를 재배포하지 않고, digest로 지정해 사용자가 직접 pull하게 한다.
   - LocalStack 이용약관(2026-03-23 시행) ✅은 "LocalStack Emulator(s)" 정의에 배포 산출물(컨테이너 이미지 포함)을 넣는다. 수정·복제·배포는 사전 서면 동의 없이 금지하고, 무료 이용은 비상업으로 제한한다. 예외는 대역폭 절감 목적의 미러링뿐이다.
   - **이 약관이 Apache-2.0 소스로 만든 과거 Community 이미지(4.14.0)에도 적용되는지는 약관에 적혀 있지 않다** ⚖️. 2026-11-29 재확인에서도 약관 본문에는 Apache-2.0, open source, Community, 과거 버전·태그에 관한 언급이 없다 ✅. Emulator 정의는 "connects to the Service via the LocalStack Platform"인 배포 산출물이라고 적는다. 이 문구가 플랫폼에 연결하지 않는 과거 이미지를 제외하는지는 해석 문제다 ⚖️.
   - 2025-12-18 공식 블로그(2026-03-17 갱신)는 "prior version tags will still be available to run without authentication", "the source code for prior versions ... will remain openly available on GitHub"라고 밝혔다 ✅. 라이선스나 약관 적용은 언급하지 않는다.
   - `4.14.0` 태그는 2026-11-29에도 익명으로 pull할 수 있다(Docker Hub `tag_status: active`, 레지스트리 manifest HEAD 200, digest 동일) ✅.
   - 이 항목은 문서 조사로 더 확인할 수 없다. 다음 확인: v0.2 착수 시 LocalStack에 서면 문의(아래 (a)).

   그래서 아래처럼 운영한다.
   - (a) LocalStack에 서면 확인을 요청하고 답변을 `docs/licensing/localstack.md`에 기록한다.
   - (b) **v4.14.0 태그 소스(Apache-2.0)로 이미지를 직접 빌드하는 경로**를 함께 둔다(§9.1). 소스 빌드 이미지는 Apache-2.0 조건으로 다룬다 ⚖️.
   - (c) 확인을 받기 전에는 "Docker Hub 이미지 사용은 각 사용자가 LocalStack 약관을 검토하고 판단할 사항"이라고 README에 적는다.
   - 현행 LocalStack(D)을 쓰는 사람은 비상업 Hobby 플랜 등 해당 조건에 동의해야 한다 ✅.
4. **Terraform(BUSL-1.1)**은 기본 경로에 넣지 않는다. 기본은 OpenTofu(MPL-2.0)다. Additional Use Grant 원문을 확인했다 ✅. 연구용 로컬 사용은 "경쟁 호스팅 제공"이 아니므로 허용 범위로 보인다 ⚖️. 배포물에는 포함하지 않는다.
5. `NOTICE`와 `third_party/LICENSES/`(v0.1)에 위 내용을 모은다.

## 5. 정답(평가) 데이터 구성

정답은 네 층으로 구성한다.

```
G0 항목 카탈로그   : CIS 항목 → 판정 조건, 자동화 분류, 근거, 영향 API       (사람 작성)
G1 준수 기준선     : 모든 대상 항목을 만족하는 최소 Terraform 구성           (사람 작성)
G2 위반 변이체     : G1에서 항목을 위반하도록 바꾼 구성 (+ 영향 항목 집합)    (연산자 + 사람 검토)
G3 drift 변이체    : G1 배포 후 API로 직접 바꾸는 변경 (IaC에는 보이지 않음) (스크립트)
```

### 5.1 G0 항목 카탈로그와 자동화 분류

항목 q마다 YAML 파일을 하나씩 둔다(`specs/cis/v7.0.0/<id>.yaml`).

- `id`, `profile`(Level 1/2), `cis_assessment`(CIS 표기 Automated/Manual. Prowler 메타데이터에서 가져온 뒤 PDF로 대조한다)
- `condition`: 판정 조건의 기술적 서술. 예: "모든 IAM 사용자 액세스 키의 생성 후 경과일 ≤ 90".
- `class`: 아래 분류 중 **하나 이상**(다중 허용)

| 분류 | 정의 | 예 |
|---|---|---|
| `S-state` | IaC plan만으로 **판정 대상 상태가 결정된다**. 대상 리소스가 plan 안에서 생성되고, 다른 경로로 덮어쓰일 수 없는 리소스 수준 속성이다 | 새로 만드는 버킷의 암호화 설정, 새로 만드는 보안 그룹 규칙 |
| `S-decl` | IaC plan으로 **선언된 의도만** 검사할 수 있다. 계정 수준 싱글턴 설정처럼 IaC 밖에 이미 값이 있거나 덮어쓰일 수 있어서, plan의 판정이 계정 상태와 같다는 보장이 없다 | 패스워드 정책, EBS 기본 암호화, Access Analyzer |
| `E` | 배포 후 API 조회로 판정할 수 있다. 그리고 무계정 백엔드가 필요한 (API, 속성)을 지원한다(엄격/완화 기준은 §7.3) | 기본 보안 그룹 규칙, 키 회전 상태 |
| `E-inproc` | 시간 의존 조건이라 **in-process 시간 조작으로만** 에뮬레이터 판정이 가능하다(Moto in-process + 시간 고정 라이브러리). server mode에는 시계 조작 endpoint가 없다 ✅ | 45일 미사용 자격 증명, 90일 키 교체 |
| `R` | 판정에 실제 계정 고유 상태가 필요하다 | root 사용자, 자격 증명 보고서의 실제 시간 경과, Organizations, 계정 연락처, Support 플랜 |
| `M` | 사람이 절차·문서를 검토해야 한다 | "root를 일상 업무에 쓰지 않는다" |

- **plan에 판정 대상이 없을 때**: 정적 검사는 `na`(판정 불가)를 낸다. 예를 들어 패스워드 정책 리소스가 plan에 없으면 "위반"이 아니라 "IaC가 선언하지 않음"이다. 선언 누락 자체를 위반으로 보는 엄격 모드는 별도 정책 집합(`policies/strict/`)으로 두고 결과를 따로 보고한다.
- `partial`: 자동 검사가 조건의 일부만 확인하면 그 범위를 적는다(예: "전 리전" 조건을 단일 리전 에뮬레이터에서만 확인).
- `time_dependent`: 시간 경과 조건이 있는지(true/false).
- `apis`: 판정에 필요한 (서비스, API, 응답 속성) 목록. §6.3 Attribute Support의 분모가 된다.
- `impl_lineage`: 백엔드별로 해당 API를 실제로 구현하는 계보. 값은 `moto`, `localstack-native`, `floci`, `unknown` 중 하나다. LocalStack 4.14.0에서 서비스가 Moto에 위임되는지는 소스(provider 코드)로 판정한다. 백엔드 독립성 분석(§6.3, §7.3)에 쓴다.
- `rationale_for_class`: 분류 근거. AWS API 문서 링크를 단다.

**분류 일치도**: 두 사람이 독립적으로 분류하고, 다중 레이블을 이진 벡터로 보아 분류별 Cohen's κ를 낸다. v0.1은 1인 작성과 1인 검토로 시작하고, κ는 v0.4에서 공식 측정한다. 1인 프로젝트로 시작하면 독립 검토자를 확보하는 것이 위험 요소다(§12).

### 5.2 G1 준수 기준선

- 항목마다 리소스를 최소화한 Terraform 모듈 묶음이다(`fixtures/baseline/`).
- 계정 수준 설정(패스워드 정책, EBS 기본 암호화, Access Analyzer 등)과 리소스 수준 설정(S3, RDS, EFS, VPC, CloudTrail, KMS, 메트릭 필터와 경보)을 포함한다.
- 모든 백엔드에서 apply가 성공해야 하는 것은 아니다. 백엔드별 apply 성공 여부 자체가 RQ3의 측정 대상이다.

### 5.3 G2 위반 변이체

용어: 여기서 "변이"는 **테스트 대상 코드가 아니라 입력(픽스처)을 변이**시킨다는 뜻이다. 그래서 고전적인 변이 테스트의 mutation score와 구분해, 지표 이름을 **Violation Detection Recall(VDR)**로 쓴다(§6.2).

- **변이 연산자 카탈로그**(`specs/mutations/operators.yaml`)를 버전 관리한다. 예:
  - `flip_bool`: `enable_key_rotation = true → false`
  - `widen_cidr`: `cidr_blocks = ["10.0.0.0/8"] → ["0.0.0.0/0"]` (포트 22/3389)
  - `remove_block`: `server_side_encryption_configuration` 삭제
  - `weaken_number`: `minimum_password_length = 14 → 13` (경계값)
  - `wildcard_policy`: IAM 정책에 `"Action": "*", "Resource": "*"` 추가
  - `drop_resource`: 리소스 삭제. 예: `aws_cloudtrail`. **다중 위반 연산자**다.
  - `region_gap`: 다중 리전 조건에서 한 리전만 누락
- **영향 항목 집합(자동 계산)**: 연산자는 적용할 때 바뀐 리소스·속성을 기록한다. 그 기록을 G0의 `apis`·`condition`이 참조하는 리소스 속성과 대조해 **영향 항목 집합 I(x)**를 자동으로 계산하고 `expected.yaml`에 적는다. 사람은 이 결과를 검토만 한다.
  - |I(x)| = 1이면 **단일 위반 변이체**다. 해당 항목의 N_q에 들어간다.
  - |I(x)| > 1이면 **다중 위반 변이체**다. N_q에 넣지 않고 따로 집계한다(§6.2 VDR_multi). 예: `drop_resource aws_cloudtrail`은 Logging 항목들과 CloudTrail 로그 그룹에 의존하는 Monitoring 항목들(메트릭 필터)에 동시에 영향을 준다.
- **경계값 쌍**: 숫자 조건이 있는 항목에는 통과 경계(예: 14)와 실패 경계(예: 13) 픽스처를 모두 둔다.
- **동치 준수 변형(negative control)**: 같은 조건을 다른 방식으로 만족하는 구성이다. 예: 버킷 정책 대신 계정 수준 Block Public Access를 쓰거나, 인라인 블록 대신 별도 리소스(`aws_s3_bucket_server_side_encryption_configuration`)를 쓴다. 이 픽스처로 FPR을 측정한다. 정적 정책이 특정 작성 방식에 과적합됐는지 드러낸다.
- **항목당 최소 수량(DoD에 포함)**: 항목 q를 Q_v(§6.2)에 넣으려면 아래 조건을 만족해야 한다. 미달 항목은 개수와 함께 보고한다.
  - 단일 위반 변이체 |N_q| ≥ 3. 연산자 종류가 2가지 이상이어야 하고, 숫자 조건이 있으면 실패 경계 1개를 포함한다.
  - 준수 픽스처 |P_q| ≥ 2. 기준선과 동치 준수 변형을 1개 이상 포함한다. 숫자 조건이 있으면 통과 경계를 포함한다.
- 변이체는 연산자로 자동 생성한 뒤 사람이 검토해 확정한다. 생성 시드와 연산자 버전을 기록한다(§9).

### 5.4 G3 drift 변이체

- G1을 배포한 뒤 boto3로 상태를 직접 바꾼다. 예: 보안 그룹 규칙 추가, 버킷 정책 교체, 키 회전 끄기.
- IaC 파일과 plan JSON은 바뀌지 않는다.
- `expected.yaml`에는 기대 판정을 두 필드로 나눠 적는다.
  - `expected_state`: 실제(에뮬레이터) 상태 기준의 판정. drift 변이체는 대상 항목에서 `fail`이다. **이것이 정답이다.**
  - `expected_static_artifact`: 정적 검사가 볼 수 있는 산출물(plan) 기준의 판정. 보통 `pass`다. 정답이 아니라, 정적 분석이 구조적으로 무엇을 볼 수 있는지 기록하는 참고 값이다.
- RQ5의 Drift Detection Rate는 `expected_state`를 기준으로 계산한다.

### 5.5 정답 검증

- 모든 픽스처는 `tofu validate`를 통과해야 한다.
- 기대 판정은 "CIS 항목 조건 → 픽스처 속성"에 대한 사람의 판단이다. 판단 근거(조건 서술과 해당 속성)를 `expected.yaml`에 함께 적는다.
- 도구 사이에 불일치가 나오면 정답 쪽 오류인지부터 다시 검토한다. 정답을 고치면 수정 기록(adjudication log)을 남긴다.
- **작성 순서 기록(증명 아님)**: 픽스처와 `expected.yaml`은 해당 항목의 정책·런타임 테스트보다 먼저 커밋한다. 하지만 커밋 순서는 **작성 순서를 증명하지 못한다**(구현 검토 M-06). v0.1의 fixture 커밋 `835fe25`와 정책 커밋 `5adf939`는 7초 차이로, 같은 작업 트리에서 같은 작성자와 같은 LLM 보조로 만들어졌다. 구현 검토 반영분(`6d9a2bf` → `6794a54`)도 같다. 그래서 v0.1 결과에서는 이 통제를 "순서 기록"으로만 주장한다.
- **강화 절차(다음 항목부터)**: (1) fixture와 정답만 담은 커밋을 먼저 원격에 push하고, 그 커밋에 서명 태그 `fixtures/<item>/<date>`를 단다. 정책은 그 push가 끝난 뒤 별도로 push한다. push와 태그는 소유자가 한다. 원격의 push 시각이 외부 타임스탬프 역할을 한다. (2) 외부 기여자에게서 정책을 보지 않고 만든 fixture를 받는다(§12). (3) 두 경우 모두 결과표에 fixture 출처(작성자 본인 / 외부)를 나눠 표시한다.
- **위반 경로 열거**: 변이체를 쓰기 전에, provider 스키마에서 같은 효과를 내는 리소스·속성을 항목마다 먼저 열거한다. 그 목록을 `specs/provider/`에 두고, 카탈로그 `iac_watch`가 목록을 모두 포함하는지 테스트한다. 2.14에서 이 절차 없이 쓴 변이체가 정책이 보는 경로 안에만 있어서 누락 세 가지를 드러내지 못했다(구현 검토 M-04). 동치 준수 변형(§5.3)의 위반 쪽 대칭이다.

## 6. 평가 지표 정의

표기:
- Q: 대상 CIS 항목 집합.
- c(q) ⊆ {S-state, S-decl, E, E-inproc, R, M}: 항목 q의 자동화 분류.
- v_t(x, q) ∈ {pass, fail, na, error}: 도구(또는 테스트 방법) t가 픽스처 x에서 항목 q에 내린 판정. `na`는 도구가 해당 항목이나 입력을 판정하지 않았다는 뜻이고, `error`는 실행이 실패했다는 뜻이다.
- P_q: 항목 q의 준수 픽스처 집합. N_q: 단일 위반 픽스처 집합(§5.3).
- C_t ⊆ Q: 도구 t가 다룬다고 **주장**하는 항목 집합(§6.2).

### 6.1 자동화 가능 범위 (RQ1)

$$\text{DeclarativeCoverage} = \frac{|\{q : c(q) \cap \{\text{S-state}, \text{S-decl}\} \neq \emptyset\}|}{|Q|}$$

$$\text{RAC}_{\text{strict}} = \frac{|\{q : \text{S-state} \in c(q) \lor E_{\text{strict}} \in c(q)\}|}{|Q|}, \qquad \text{RAC}_{\text{lenient}} = \frac{|\{q : c(q) \cap \{\text{S-state}, \text{S-decl}, E_{\text{lenient}}, \text{E-inproc}\} \neq \emptyset\}|}{|Q|}$$

$$\text{AutomatableCoverage} = \frac{|\{q : c(q) \cap \{\text{S-state}, \text{S-decl}, E, \text{E-inproc}, R\} \neq \emptyset\}|}{|Q|}$$

- RAC_strict는 "IaC 선언이 곧 상태인 정적 검사"와 "독립 계보 2개 이상이 지원하는 런타임 검사"만 센다. RQ1의 주 지표다.
- **시간 항목 처리**: RAC는 `time_dependent` 항목을 포함한 값과 제외한 값을 둘 다 보고한다. 포함할 때 그 항목이 `E-inproc`만 가진다면 RAC_strict에서는 0으로 센다.
- `partial` 항목을 0.5로 센 가중 버전을 함께 보고한다(민감도 분석).
- Level 1/2별, 섹션별, 백엔드별로 분해해서 보고한다.

### 6.2 테스트 정확도와 주장 검증 (RQ2, RQ4)

**판정 처리 규칙(고정)**

항목 q, 도구 t, |N_q| ≥ 1, |P_q| ≥ 1일 때:

$$\text{VDR}_t(q) = \frac{|\{x \in N_q : v_t(x,q) = \text{fail}\}|}{|N_q|}$$

$$\text{FPR}_t(q) = \frac{|\{x \in P_q : v_t(x,q) = \text{fail}\}|}{|P_q|}$$

$$\text{Abstain}_t(q) = \frac{|\{x \in N_q \cup P_q : v_t(x,q) \in \{\text{na}, \text{error}\}\}|}{|N_q| + |P_q|}$$

- 두 지표 모두 분자에는 `fail`만 센다. `na`와 `error`는 분모에는 포함하고 분자에는 넣지 않는다. 그래서 위반 픽스처의 `na`/`error`는 VDR을 낮추고, 준수 픽스처의 `na`/`error`는 FPR을 올리지 않는다. 대신 Abstain으로 따로 드러낸다.
- **민감도 분석**: `error`를 `fail`로 본 VDR/FPR도 함께 보고한다.
- |N_q| = 0이거나 |P_q| = 0이면 해당 지표를 정의하지 않는다. 그 항목은 VC 계산에서 빼고, 뺀 개수를 보고한다.
- **집계**: 항목 단위 macro 평균이 주 지표다. 픽스처 단위 micro 평균은 보조다.
- **VDR_multi**: 다중 위반 변이체에 대해 영향 항목 각각의 fail 비율을 계산한다. 보조 지표다.

**검증 가능 집합**

$$Q_v = \{q : c(q) \cap \{\text{S-state}, \text{S-decl}, E, \text{E-inproc}\} \neq \emptyset,\ |N_q| \ge 3,\ |P_q| \ge 2\}$$

런타임 도구 t를 백엔드 b에서 실행할 때는, 백엔드가 판정에 필요한 속성을 모두 지원하는 항목으로 한정한다.

$$Q_{v,b} = \{q \in Q_v : \text{AttributeSupport}_b(q) = 1\}$$

이렇게 해야 에뮬레이터가 지원하지 않아서 생긴 실패를 도구의 실패로 잘못 세지 않는다.

- AttributeSupport_b(q)는 응답에 해당 속성 키가 실제로 있을 때만 지원으로 센다. 호출이 성공했지만 속성이 빠진 응답은 `unsupported`이고, 그 fixture의 판정은 `error`다. 선택된 fixture가 그 항목을 한 번도 실행하지 않았으면 값이 없고, 그 항목은 Q_{v,b}에서 빠진다(v0.2 구현).
- 에뮬레이터에서 `tofu apply`가 실패한 fixture는 주 지표에서 `error`로 분모에 남는다. 이와 별도로 **배포 조건부 정확도**(apply에 성공한 fixture만으로 같은 계산)를 보조 지표로 보고한다. 검사의 실패와 배포 실패를 나눠 읽기 위해서다.

**Validated Coverage**

$$\text{VC}_t = \frac{|\{q \in Q_v : \text{VDR}_t(q) = 1 \land \text{FPR}_t(q) = 0\}|}{|Q_v|}$$

허용 기준을 완화한 VC_t^{0.9}(VDR ≥ 0.9, FPR ≤ 0.1)도 보고한다.

**주장 검증(실행한 도구만)**

$$\text{ClaimPrecision}_t = \frac{|\{q \in C_t \cap Q_{v,b} : \text{VDR}_t(q) \ge 0.9 \land \text{FPR}_t(q) \le 0.1\}|}{|C_t \cap Q_{v,b}|}, \qquad \text{ClaimGap}_t = 1 - \text{ClaimPrecision}_t$$

- **R·M 항목은 "검증 불가(unverifiable)" 범주로 따로 보고하고, Claim Gap 계산에서 뺀다.** 이 프로젝트가 검증할 수 없는 항목을 도구의 실패로 세지 않기 위해서다.
- C_t의 출처는 도구별로 다르다.
  - **Prowler**: 고정 버전 compliance JSON에서 `Checks`가 비어 있지 않은 항목. 7.0 기준 66/70 ✅.
  - **Security Hub(B4)**: 실행하지 않으므로 VC와 Claim Gap을 정의하지 않는다. 대신 문서상 주장 커버리지 |C_SH|/|Q|만 계산하고, Q_v와 겹치는 정도(Jaccard)를 **"주장 비교"**로만 보고한다. "검증 실패"로 표기하지 않는다.
  - **Checkov(B1)**: 오픈소스판에서 도구 자체의 CIS 주장을 확인할 수 없다 🔶. 그래서 **Claim Gap 대상에서 뺀다.** 정확도(VDR, FPR, Abstain)만 비교한다. 이때 쓰는 "Checkov 검사 ID → CIS 항목" 대응표는 연구자가 만든 것이다. 아래 규칙으로 연구자 자유도를 줄인다.
    1. 대응 기준을 문서화한다. 같은 리소스 유형에서 같은 속성 조건을 검사할 때만 대응시킨다.
    2. 대응표는 이 프로젝트 정책보다 먼저 커밋한다.
    3. 두 사람이 독립적으로 작성해 κ를 보고한다(v0.4).
    4. Checkov 관리자에게 검토를 요청한다.
    5. 대응을 "넓게"와 "좁게" 두 가지로 잡은 결과를 함께 보고한다.

### 6.3 에뮬레이터 지원 범위와 합의 (RQ3)

백엔드 b에 대해:

$$\text{DeploySuccess}_b = \frac{\#\text{apply 성공 픽스처}}{\#\text{전체 픽스처}}$$

$$\text{AttributeSupport}_b(q) = \frac{|\{(api, attr) \in \text{apis}(q) : b\text{에서 응답이 오고 값이 있음}\}|}{|\text{apis}(q)|}$$

백엔드 쌍 (b₁, b₂)에 대해, 비교 가능한 쌍 집합 K = {(x, q) : 두 백엔드가 모두 pass/fail 판정을 냄}이라 하자.

$$\text{Agreement}(b_1,b_2) = \frac{|\{(x,q) \in K : v(x,q;b_1) = v(x,q;b_2)\}|}{|K|}, \qquad \text{ComparableRate}(b_1,b_2) = \frac{|K|}{|\{(x,q)\ \text{전체}\}|}$$

- 우연 일치를 보정하려고 Cohen's κ를 함께 낸다.
- ComparableRate를 반드시 같이 보고한다. 지원 범위가 좁을수록 일치율이 높게 나오는 선택 편향이 있기 때문이다.
- **계보 구분**: 각 (x, q)에서 두 백엔드가 그 API를 같은 계보로 구현하는지(`impl_lineage`, §5.1)에 따라 쌍을 **독립 쌍**과 **공유 구현 쌍**으로 나눈다. 일치율도 둘로 나눠 보고한다. 예를 들어 LocalStack 4.14.0이 Moto에 위임하는 서비스에서 A–B 쌍은 공유 구현 쌍이다. **공유 구현 쌍의 일치는 충실도 근거로 쓰지 않는다.**
- 기대 판정 대비 백엔드별 정확도: Acc_b = 기대 판정과 일치한 (x, q) 비율.
- 불일치는 **편차 카탈로그**(`results/<run>/deviations.json`)에 남긴다. 기록 항목은 백엔드, 계보, API, 기대 동작, 관찰 동작, 재현 픽스처다. 공개 버그 리포트에 쓸 수 있는 형태로 만든다.
- **해석 제한**: 백엔드끼리 일치해도 AWS와 같다는 뜻은 아니다. 실계정 보정(E6)이 없으면 이 절의 결론은 **"에뮬레이터 간 합의"**로만 서술한다.
- (선택, E6) **Real-AWS Agreement**: 사용자 소유 샌드박스 계정의 결과와 비교한 일치율이다. 계정 없이 재현하는 기본 결과와 분리해서 보고한다.

### 6.4 선언 vs 런타임, drift (RQ5)

$$\text{StaticRuntimeAgreement}(q) = \frac{|\{x : v_{\text{static}}(x,q) = v_{\text{runtime}}(x,q)\}|}{|\{x : \text{둘 다 pass/fail 판정}\}|}$$

여기서 q는 정적 분류(S-state 또는 S-decl)와 E를 함께 가진 항목이다.

$$\text{DriftDetectionRate}_t = \frac{|\{x \in G3 : v_t(x,q_x) = \text{fail}\}|}{|G3|} \quad (\text{기준: } \texttt{expected\_state})$$

### 6.5 운영 지표

- 스위트 전체 실행 시간(백엔드별), 픽스처당 평균 시간(apply, 검사, destroy, 초기화), 컨테이너 기동 시간
- 에뮬레이터 메모리 최대치
- **결정론 검사**: 같은 커밋과 같은 digest에서 2회 실행해 판정 벡터와 (Moto seed를 쓰는 경우) ARN 수준 출력이 일치하는지 본다. 1.0이어야 하며, 아니면 원인을 기록한다.

### 6.6 통계

- 표본 단위: 픽스처는 항목 안에 군집되어 있어 서로 독립이 아니다. 그래서 **주 분석 단위는 항목**이다.
- 비율 지표(VC, RAC, ClaimPrecision 등 항목 수 기반)에는 **Wilson 95% CI**를 붙인다.
- 도구 간 주 비교에는 항목 단위 쌍체 차이(예: VDR_t1(q) − VDR_t2(q))의 **항목 클러스터 부트스트랩 95% CI**(10,000회, 시드 고정)를 쓰고, 보조로 **부호 검정**을 쓴다. 픽스처 단위 **McNemar 검정**은 독립성 가정이 깨지므로 참고용 보조로만 보고한다.
- **검정력에 관한 사전 서술**: |Q_v|가 30~50개 규모라고 보면, 항목 단위 비율 차이 0.10을 95% CI로 구분하기는 어렵다(p=0.5일 때 95% Wilson 반폭은 n=30에서 0.169, n=40에서 0.148, n=50에서 0.134다. 계산은 확인했다 ✅. 입력인 |Q_v| 규모가 가정이므로 ⚠️ v0.1에서 실제 |Q_v|로 다시 계산한다). 그래서 H2는 "CI 하한 > 0"이라는 약한 기준으로 판정하고, 효과 크기는 점추정과 CI로 보고한다. 표본이 부족하다는 점을 결과에 명시한다.
- 주요 비교가 여러 개면 Holm 보정을 한다.
- 모든 지표를 섹션별, Level별, 백엔드별, 계보별로 분해해 보고한다.

## 7. 실험 설계와 기준선

### 7.1 실험 목록

| ID | 내용 | 입력 | 산출 |
|---|---|---|---|
| E1 | 항목 카탈로그와 자동화 분류 | CIS v7.0.0(+v5.0.0 crosswalk) | §6.1 지표, 분류표 |
| E2 | 정적 정책 정확도 | G1, G2 plan JSON | Conftest/Checkov/Trivy의 VDR, FPR, Abstain, VC |
| E3 | 런타임 테스트 정확도 | G1, G2를 백엔드별로 apply | pytest 런타임 검사와 Prowler의 같은 지표, Prowler Claim Gap |
| E4 | 에뮬레이터 지원과 합의 | E3 결과 | §6.3 지표(계보 구분), 편차 카탈로그 |
| E5 | drift | G3 | §6.4 지표 |
| E6 (선택, opt-in) | 실계정 보정 | 사용자 소유 샌드박스 계정 | Real-AWS Agreement. 기본 결과와 분리 |

### 7.2 기준선(baseline)

| ID | 기준선 | 목적 |
|---|---|---|
| B0-always-fail / B0-always-pass | 모든 항목을 무조건 fail 또는 pass로 판정 | 지표가 제대로 동작하는지 확인. VDR과 FPR의 상한·하한 |
| B1-checkov | Checkov 기본 정책 묶음(고정 버전), plan JSON 입력 | 정적 기존 도구. **정확도만 비교, Claim Gap 제외**(§6.2) |
| B2-trivy (선택) | Trivy config 스캔 | 정적 기존 도구 2. Checkov와 같은 규칙으로 처리 |
| B3-prowler | Prowler CIS 7.0 프레임워크. `AWS_ENDPOINT_URL`로 에뮬레이터를 대상으로 실행 | 런타임 기존 도구. STS endpoint 전달과, 나머지 클라이언트가 `AWS_ENDPOINT_URL`을 botocore 경유로 따른다는 점은 코드로 확인했다 ✅. 실제 실행에서 리전 열거와 서비스별 검사가 끝까지 도는지는 v0.3 착수 시 확인한다 🔶. 실행이 불가능한 검사는 `error`로 기록하고 Q_{v,b}에서 뺀다 |
| B4-securityhub-doc | Security Hub v5.0.0 대응표 | 문서상 주장 커버리지 비교만 한다(계정 필요, 실행 안 함). v5.0.0 crosswalk로 비교 |
| **ours-static** | 이 프로젝트의 Rego 정책 | — |
| **ours-runtime** | 이 프로젝트의 pytest + boto3 검사 | — |

### 7.3 에뮬레이터 백엔드 전략

| ID | 백엔드 | 구현 계보 | 계정 필요 | 재현성 기본 경로 | 메모 |
|---|---|---|---|---|---|
| A | LocalStack Community `4.14.0`. Docker Hub digest `sha256:3ebc3759…` ✅. **v4.14.0 소스 빌드 이미지도 둔다** | `localstack-native` + `moto`(서비스별로 다름. `moto-ext` 의존 ✅) | 아니오 ✅ (과거 태그는 인증 없이 실행 가능, 공식 블로그) | **예** | 아카이브되어 보안 패치와 기능 업데이트가 없다 ✅. 이미지 이용 조건은 ⚖️(§4.4-3) |
| B | Moto server `5.2.6` | `moto` | 아니오 | **예** | 활성 유지보수. `/moto-api/reset`으로 상태 초기화, `/moto-api/seed`로 ID 생성을 결정적으로 만든다 ✅. 시계 조작 endpoint는 없다 ✅ |
| C | Floci `2.5.0` | `floci`(Java, 별도 코드베이스, Moto·LocalStack 의존 없음) ✅ | 아니오 ✅(README·소스. 자격 증명은 비어 있지 않은 아무 값) | **엄격 기준의 필수 후보** | 신생 프로젝트(2026-02 생성) ✅. 서비스 범위는 아래 표 ✅. 동작 충실도는 ⚠️. v0.2에서 평가를 시작한다 |
| D | LocalStack for AWS `2026.x` | `localstack-native` + ? ⚠️ | **예**(auth token) ✅ | 아니오 | 비상업 Hobby 무료 플랜과 OSS 후원 라이선스(승인 필요)가 있다 ✅. 결과는 참고 열로만 보고 |

**E 판정 기준**
- **E_strict**: 판정에 필요한 (API, 속성)을 **서로 다른 구현 계보 2개 이상**의 백엔드가 지원하고, 그 백엔드들의 판정이 기대 판정과 같다. A와 B가 같은 Moto 구현을 쓰는 서비스에서는 A와 B를 합쳐 계보 1개로 센다. 그러면 해당 서비스는 C(Floci)나 A의 `localstack-native` 구현이 있어야 엄격 기준을 만족할 수 있다.
- **E_lenient**: 백엔드 1개 이상이 지원하고, 판정이 기대 판정과 같다.
- **C를 확보하지 못할 때**: Floci가 v0.2 평가에서 쓸 수 없는 상태로 판정되면 E_strict는 "A의 `localstack-native` 대 B" 쌍으로만 성립한다. 이 제약을 결과에 명시한다.
- 백엔드 A는 아카이브된 이미지다. 루프백(localhost)에만 바인딩하고 외부 네트워크에 노출하지 않는다(§11).

**서비스별 구현 계보 (2026-11-29 소스 확인)**

A는 `localstack-core/localstack/services/providers.py@v4.14.0`, B는 `moto/` 모듈 목록`@5.2.6`, C는 `docs/services/`와 핸들러`@2.5.0` 기준이다. "있음"은 서비스 구현이 있다는 뜻이다. CIS 판정에 필요한 연산과 속성이 모두 있는지는 v0.2의 AttributeSupport 측정 대상이다 ⚠️.

| 서비스 | A LocalStack 4.14.0 | B Moto 5.2.6 | C Floci 2.5.0 | E_strict에 쓸 수 있는 계보 |
|---|---|---|---|---|
| IAM | 혼합(`IamProvider` + Moto fallback. 액세스 키 생성·조회·`GetAccessKeyLastUsed`는 Moto) ✅ | 있음 | 있음(암호 정책, 자격 증명 보고서, 가상 MFA) ✅ | moto, floci (+일부 연산 localstack-native) |
| STS | 대부분 Moto ✅ | 있음 | 있음 ✅ | moto, floci |
| S3 | native(Moto 없음) ✅ | 있음 | 있음. MFA Delete 없음, 버킷 정책 평가는 기본 꺼짐 ✅ | localstack-native, moto, floci |
| S3 Control(계정 수준 퍼블릭 액세스 차단) | 대부분 Moto(태그 연산만 native) ✅ | 있음 | ⚠️ 미확인(v0.2 평가) | moto(+floci ⚠️) |
| Config | 전부 Moto(빈 provider 클래스) ✅ | 있음 | 있음 ✅ | moto, floci |
| KMS | native ✅ | 있음 | 있음(키 회전 포함) ✅ | localstack-native, moto, floci |
| EC2(보안 그룹, NACL, flow log, EBS 기본 암호화, IMDSv2) | 대부분 Moto ✅ | 있음 | 있음 ✅ | moto, floci (+일부 연산 localstack-native) |
| CloudWatch Logs(메트릭 필터) | 혼합 ✅ | 있음 | 있음 ✅ | moto, floci (+일부) |
| CloudWatch(경보) | native(기본 v2) ✅ | 있음 | 있음 ✅ | localstack-native, moto, floci |
| SNS | native ✅ | 있음 | 있음 ✅ | localstack-native, moto, floci |
| **CloudTrail** | **없음** ✅ | 있음 | 있음 ✅ | moto, floci |
| Security Hub | 없음 ✅ | 있음(범위 ⚠️, v0.2 측정) | 부분(컨트롤·finding 평가 없음) ✅ | moto(+floci 부분) |
| IAM Access Analyzer | 없음 ✅ | **없음**(모듈 없음) ✅ | 부분(analyzer CRUD, `ValidatePolicy`만. finding API 없음) ✅ | 사실상 없음 → `R` 후보 |
| RDS, EFS | 없음 ✅ | 있음 | 있음 ✅ | moto, floci |
| Organizations, Account | 없음 ✅ | 있음 | ⚠️ 미확인(v0.2 평가) | moto(+floci ⚠️) |

이 표에서 나오는 설계 결과는 세 가지다.
- CloudTrail·Config·EC2·IAM 항목은 A가 독립 계보를 보태지 못한다. 이 항목들의 E_strict는 **Floci가 v0.2 평가를 통과할 때만** 성립한다. Floci가 부적합하면 Logging 섹션 대부분이 E_lenient에 머문다(§15 열린 질문 4).
- A 대 B 쌍의 일치율은 S3·KMS·CloudWatch·SNS에서만 독립 쌍 비교로 쓴다. 나머지 서비스에서는 공유 구현 쌍으로 분류한다(§6.3).
- Access Analyzer 기반 항목은 무계정 백엔드로 판정할 수 없다. `R`로 분류하고 Q_v에서 뺀다.

### 7.4 실행 절차 (항목·픽스처 단위)

```
for backend in [A, B, C, (D)]:
  start backend (digest 고정, 새 컨테이너; B는 실험 시드로 /moto-api/seed 설정)
  for fixture x in G1 ∪ G2 (∪ G3):
    tofu init/plan → plan.json  ──▶ ours-static, B1, B2  (백엔드와 무관하므로 1회만)
    tofu apply (endpoint = backend)
    (G3이면 drift 스크립트 실행)
    ours-runtime, B3 실행 → 판정 (출력은 whitelist로 정규화)
    tofu destroy, 백엔드 상태 초기화 (reset API 또는 컨테이너 재시작)
  stop backend
score → report
```

- 픽스처 사이의 상태 오염을 막기 위해 픽스처마다 백엔드 상태를 초기화한다.
- **실행 시간 추정(가정, ⚠️ v0.2에서 실측)**: 전체 픽스처 수는 약 70항목 × 항목당 약 5개 = 약 350개다.
  - 무계정 백엔드 3개를 쓰고 픽스처당 30~60초(apply + 검사 + destroy + reset)라고 가정하면 1회 전체 실행에 약 9~18시간이 걸린다.
  - 대응 1: CI는 변경된 항목의 픽스처만 돌린다.
  - 대응 2: 전체 실행은 야간 작업으로 돌린다.
  - 대응 3: 컨테이너 재시작 대신 reset API를 쓴다.
  - 대응 4: 서로 겹치지 않는 리소스를 쓰는 리소스 수준 픽스처는 묶어서 실행하는 최적화를 v0.6에서 검토한다(격리가 유지된다는 검증이 먼저 필요하다).

### 7.5 E6 실계정 보정 (선택)

- 사용자가 `--allow-real-aws` 플래그와 계정 ID 허용 목록을 둘 다 지정할 때만 실행한다. STS `GetCallerIdentity` 결과가 허용 목록에 없으면 중단한다.
- 위험 변이체는 실계정에서 만들지 않는다(차단 목록). 예를 들어 공개 버킷 변이체는 만들지 않는다. `0.0.0.0/0` 보안 그룹은 인스턴스 없이 그룹만 만든다.
- **비용 상한과 정리**
  - 실행 전에 AWS Budgets 상한(예: 월 USD 20. 아래 추정으로 1회 약 USD 5, 월 3회와 여유분)이 설정되어 있는지 확인하고, 없으면 실행을 거부한다. 비용 알림 예산은 무료다 ✅(AWS Budgets 요금 페이지).
  - 모든 리소스에 `abt:run_id` 태그를 단다. 실행이 끝나면 태그 기준 정리 스크립트로 남은 리소스가 0개인지 확인한다.
  - KMS 키, CloudTrail·Config 기록, S3 저장 같은 잔존 비용 항목을 예상 비용 표(`docs/e6-cost.md`)에 적는다. 금액은 공개 요금표로 계산하고 계산일을 기록한다. 첫 추정은 아래 표다.
  - KMS 키는 삭제를 예약하면 요금이 붙지 않는다 ✅("There is no charge for customer managed KMS keys that you manage and are scheduled for deletion"). 이전 초안의 "삭제 대기 기간 동안 비용 발생"은 틀린 서술이라 고쳤다. 다만 키 요금은 시간 단위 비례이므로 삭제 예약을 실행 직후에 건다.

**E6 1회 실행 비용 추정 (추정치)**

- 조회일 2026-11-29. 단가는 us-east-1 기준이다. 출처는 각 서비스 공식 요금 페이지와 AWS Price List API(`pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<service>/current/us-east-1/index.json`, 게시일 2026-11-25)다.
- 가정: 1회 실행은 런타임 검증 대상 항목의 준수·위반 픽스처를 순서대로 배포하고 지우며, 약 2시간 걸린다. 계정에는 이미 다른 trail이 있다고 보고 CloudTrail 첫 사본 무료를 적용하지 않는다(보수적).
- **파일럿 측정 후 갱신한다.** v0.6~v0.9의 E6 구현 때 첫 실행의 AWS Cost Explorer 실측으로 이 표를 바꾸고, 차이를 기록한다.

| 항목 | 가정(수량) | 단가 | 추정 금액(USD) | 확인 |
|---|---|---|---|---|
| KMS 고객 관리형 키 | 10개 × 2시간 | $1/월, 시간 비례 | 0.03 | ✅ |
| KMS API 요청 | 2,000건 | 월 20,000건 무료, 이후 $0.03/1만 건 | 0 | ✅ |
| CloudTrail 관리 이벤트 추가 사본 | 5,000건 | $2.00/10만 건 | 0.10 | ✅(Price List API) |
| CloudTrail 데이터 이벤트 | 10,000건 | $0.10/10만 건 | 0.01 | ✅(Price List API) |
| Config 구성 항목(연속 기록) | 500건 | $0.003/건 | 1.50 | ✅ |
| Config 규칙 평가 | 20개 규칙 × 50회 = 1,000건 | $0.001/건(첫 10만 건) | 1.00 | ✅ |
| S3 PUT/LIST | 10,000건 | $0.005/1,000건 | 0.05 | ✅(Price List API) |
| S3 GET | 10,000건 | $0.0004/1,000건 | 0.004 | ✅(Price List API) |
| S3 저장 | 1 GB × 2시간 | $0.023/GB-월 | ≈0 | ✅(Price List API) |
| CloudWatch 경보 | 16개(Monitoring 섹션) | $0.10/경보-월. 보수적으로 한 달 전체를 계산 | 1.60 | ✅ 단가 / 시간 비례 여부 ⚠️ |
| CloudWatch Logs 수집 | 1 GB | $0.50/GB | 0.50 | ✅(Price List API) |
| VPC flow log(CloudWatch Logs 전달) | 0.5 GB | vended logs $0.50/GB(첫 10 TB) | 0.25 | 🔶(flow log에 vended 요율 적용은 요금 표 해석) |
| SNS | 1,000건 | 월 100만 건 무료 | 0 | 🔶(Price List API만 확인) |
| IAM Access Analyzer(외부 접근) | 분석기 1개 | 무료 | 0 | ✅ |
| Security Hub CSPM | 켜지 않음(B4는 문서 비교만) | $0.001/검사 | 0 | ✅ |
| AWS Budgets | 알림 예산 1개 | 무료 | 0 | ✅ |
| **합계** | | | **약 5.04** | 추정 |

- 위험 요소: 미사용 접근 분석기($0.20/역할·사용자-월), 내부 접근 분석($9.00/리소스-월), Security Hub CSPM, CloudTrail Lake는 단가가 높거나 누적된다. E6 기본 구성에서 켜지 않고, 정리 스크립트가 꺼졌는지 확인한다 ✅(단가는 각 요금 페이지).
- 결과는 계정 식별자를 지운 집계만 공개한다.

## 8. 아키텍처와 디렉터리 구조

### 8.1 파이프라인

```
 specs/cis (G0) ──┐
                  ▼
 fixtures (G1,G2) ──▶ tofu plan ──▶ plan.json ──┬──▶ conftest (ours-static) ──┐
        │                                       ├──▶ checkov / trivy ─────────┤
        │                                       │                             │
        └──▶ tofu apply ──▶ [backend A|B|C|D] ──┼──▶ pytest+boto3 (ours-rt) ──┤
                 ▲               │              └──▶ prowler ─────────────────┤
     drift (G3) ─┘               │                                            ▼
                                 └── API trace ──▶ deviations     normalize (whitelist)
                                                                             ▼
                     tool-maps (도구 검사 ID → CIS 항목) ───────▶ verdicts.jsonl ──▶ score
                                                                                      ▼
                                                                        report (JSON + Markdown)
```

- 모든 판정은 공통 레코드로 정규화한다: `{run_id, backend, lineage, fixture_id, cis_id, tool, check_id, verdict, resource_logical_id, duration_ms}`.
- **허용 필드 목록(whitelist)**: 위 필드만 남긴다. 도구 출력의 자유 텍스트 필드(설명, 근거, 교정 방법, 감사 절차 등)는 버린다. 이렇게 해서 CIS 본문이 결과물에 섞이지 않게 한다(§4.4-2). 디버깅에 필요한 원본 출력은 `.work/`에만 둔다.
- 정책과 테스트는 항목 ID로 연결한다. Rego 패키지 이름과 pytest 마커에 `cis_7_0_<id>`를 쓴다.

### 8.1a 사용자 점검 경로 (v0.3)

```
abt scan iac <dir|plan.json|state.json>
  dir → iacplan.plan_directory: preflight(external·저장소 모듈 출처) → 임시 사본(로컬 모듈 포함, terraform.d 제외)
        + override → tofu init(코드가 지정한 출처) → 잠금 파일 provider 검사
        → tofu plan(로컬 Moto + egress gate) → show -json
  plan/state JSON → scan.load_plan_file(입력 검증, 크기 상한)
  → scan.evaluate_plan(OPA, policies/) → sourcemap.locate(file:line) → ScanReport
abt scan account [--profile] [--region ...]
  readonly.ReadOnlySession(allow-list before-call 훅) → sts 신원 표시·확인
  → account_checks.ACCOUNT_CHECKS(전역 1회, 리전별) → ScanReport
ScanReport → scan_output: report.md, report.html, findings.json, findings.sarif, 종료 코드
```

- 항목별 제목, 근거(why), 고치는 법(fix), AWS 문서 링크, 점검 모드(`scan: {iac, account}`)는 카탈로그(§5.1)에 둔다. 연구용 `implemented`(벤치마크가 측정하는 항목)와 분리해서, v0.1·v0.2의 항목 집합과 골든 결과가 바뀌지 않는다.
- 설치된 도구는 정책·카탈로그·잠금 파일을 패키지 안(`abt/_data/`)에서 읽고, 내려받은 도구와 작업 파일은 사용자 캐시(`~/.cache/abt`)에 둔다. fixture가 필요한 연구 명령은 clone에서만 돈다.

### 8.2 디렉터리 구조 (계획)

v0.1 실제 구조와의 차이(plan JSON 위치, fixture 디렉터리, 정책 경로, `tools.lock.json`)는 §13 "v0.1 구현 현황"에 있다.

```
aws-baseline-tests/
├── DESIGN.md  README.md  LICENSE  NOTICE  CONTRIBUTING.md  CITATION.cff
├── pyproject.toml  uv.lock                 # 오케스트레이터, 런타임 테스트, 채점기
├── compose.yaml                            # 백엔드 컨테이너(digest 고정, 루프백 바인딩)
├── backends/localstack-ce-4.14.0/          # v4.14.0 소스 빌드 정의(소스 커밋 SHA 고정)
├── tools.lock.yaml                         # OPA/Conftest/OpenTofu/Checkov/Prowler/Trivy 버전·해시
├── src/abt/
│   ├── cli.py                              # abt catalog|plan|static|deploy|runtime|drift|score|report|run
│   ├── backends/                           # localstack_ce.py, moto.py, floci.py, localstack.py (endpoint, reset, seed)
│   ├── iac/                                # tofu 래퍼, provider endpoint override 생성
│   ├── runners/                            # conftest.py, checkov.py, trivy.py, prowler.py → 공통 verdict(whitelist)
│   ├── guards/                             # 자격 증명 격리, 공용 endpoint 차단(하위 프로세스 포함)
│   ├── mutations/                          # 연산자 적용, 영향 항목 집합 계산, 변이체 생성(시드)
│   ├── drift/                              # G3 boto3 스크립트
│   ├── scoring/                            # coverage.py, accuracy.py, fidelity.py, drift.py, stats.py
│   └── report/
├── policies/                               # Rego (ours-static)
│   ├── cis_7_0/<section>/<id>.rego  + <id>_test.rego
│   └── strict/                             # 선언 누락을 위반으로 보는 엄격 모드
├── runtime_tests/                          # pytest (ours-runtime)
│   └── cis_7_0/test_<id>.py
├── fixtures/
│   ├── baseline/                           # G1
│   ├── mutants/<cis_id>/<mutant_id>/       # G2 (main.tf + expected.yaml)
│   └── drift/<cis_id>/<drift_id>.yaml      # G3 (expected_state, expected_static_artifact)
├── specs/
│   ├── cis/VERSION                         # 대상 버전과 결정 근거
│   ├── cis/v7.0.0/<id>.yaml                # G0 카탈로그 (자체 요약, CIS 문구 미포함)
│   ├── cis/crosswalk-v5.0.0.yaml           # v7.0.0 ↔ v5.0.0 대응
│   ├── mutations/operators.yaml
│   ├── lineage/localstack-4.14.0.yaml      # 서비스별 구현 계보(moto 위임 여부)
│   └── tool-maps/{checkov,trivy,prowler,securityhub}.yaml
├── prereg/                                 # 사전 등록 가설·판정 기준 (서명 태그로 고정)
├── experiments/*.yaml                      # 실행 구성(백엔드, 도구, 시드)
├── docs/                                   # 분류 가이드, 지표 상세, 백엔드 설정, licensing/, e6-cost.md
├── third_party/LICENSES/
├── tests/                                  # 채점기 단위 테스트, 골든 테스트
├── .work/        (gitignore)               # tofu 작업 디렉터리, plan.json, 원본 도구 출력
└── results/      (gitignore; 공개 결과는 CIS 문구 검사 통과 후 releases/로 승격)
```

## 9. 재현성

### 9.1 고정(pinning) 대상

| 대상 | 고정 방식 | 작성일 기준 값 |
|---|---|---|
| CIS 버전 | `specs/cis/VERSION` | v7.0.0(잠정), crosswalk v5.0.0. 결정 규칙은 §4.1 |
| 백엔드 A (Docker Hub) | 태그가 아니라 **매니페스트 digest** | LocalStack CE `4.14.0` = `sha256:3ebc37595918b8accb852f8048fef2aff047d465167edd655528065b07bc364a` ✅ (멀티 아키텍처 인덱스 digest, Docker Hub API) |
| 백엔드 A (소스 빌드) | `localstack/localstack` v4.14.0 태그의 커밋 SHA + 빌드 결과 digest 기록 | 소스는 Apache-2.0 ✅. 저장소에 Dockerfile이 있다 ✅. 베이스 이미지는 digest로 고정돼 있다 ✅(`python:3.13.12-slim-trixie@sha256:…`). 하지만 원본 Dockerfile은 그대로는 재현되지 않는다 ✅. `requirements-*.txt`는 `==` 고정이지만 해시가 없다. 빌드 중에 고정되지 않은 것을 내려받는다: apt 패키지, `nodejs.org/dist/latest-v22.x`, `npm@latest`, `pip install --upgrade awscli…`, **`pip install --upgrade --pre localstack`(현재 CLI를 가져옴)**, `lpm install`(GitHub 릴리스, Maven, `dynamodb_local_latest.zip`). 그래서 이 프로젝트는 이 부분들을 고정한 **수정 Dockerfile**을 `backends/localstack-ce-4.14.0/`에 둔다(Apache-2.0 수정본, 변경 사항 표시). 목표는 비트 단위 동일이 아니라 기능 동등이다. 공개 digest와 같은 이미지는 만들 수 없다. 기능 동등 여부는 ⚠️ v0.2에서 A(Docker Hub)와 A(소스 빌드)의 판정 비교로 검증 |
| 이미지 보존 | 이미지를 OCI 아카이브(`docker save`)로 만들어 해시를 기록하고, 보존처를 정한다 | Apache-2.0 소스 빌드 이미지만 공개 보존 대상이다. Docker Hub 이미지는 약관 확인 결과(§4.4-3)에 따라 다룬다. 소스 보존은 Software Heritage 같은 공개 아카이브를 검토한다 ⚠️ |
| Moto | PyPI 정확한 버전 + 해시(`uv.lock`) 또는 이미지 digest | 5.2.6 ✅. v0.2는 둘 다 쓴다: `B-moto-pypi`(`uv.lock`의 `moto==5.2.6`)와 `B-moto-docker`(`docker.io/motoserver/moto` 인덱스 digest `sha256:344e076f…`, `emulators.lock.json`) ✅(2026-11-30 `docker buildx imagetools inspect`) |
| Floci | 이미지 digest 또는 릴리스 아티팩트 해시 | 2.5.0 ✅. `docker.io/floci/floci` 인덱스 digest `sha256:a0fbf944…`, 이미지 라벨의 소스 리비전 `53ebf2a1…`, 라이선스 라벨 MIT ✅(2026-11-30, `emulators.lock.json`) |
| OpenTofu | 바이너리 버전 + SHA-256 | v1.13.10 ✅ |
| AWS provider | `.terraform.lock.hcl` 커밋 | v6.74.0 ✅ (백엔드 A와 호환되는지는 ⚠️. 공개 근거가 없다: LocalStack 문서는 "5.x and later"만 적고, 저장소 테스트는 provider를 고정하지 않는다. v0.2 첫 apply에서 확인한다. 호환되지 않으면 v4.14.0 공개일(2026-02-26) 무렵 provider로 낮춰 고정하고 기록) |
| OPA / Conftest | 바이너리 버전 + SHA-256 | v1.23.0 / v0.71.1 ✅ |
| Checkov / Prowler / Trivy | 정확한 버전(`uv.lock` 또는 바이너리 해시) | 3.4.11 / 5.53.0 / v0.76.2 ✅ |
| Prowler compliance 매핑 | Prowler 릴리스 태그의 파일 SHA-256 | 5.53.0 시점 `cis_7.0_aws.json` |
| Python | `uv.lock`, Python 3.12+ | — |
| 오케스트레이터 | **호스트에서 실행**한다(`uv run`). 컨테이너 실행 경로는 선택이며, 그때도 에뮬레이터 컨테이너는 호스트 compose로 띄운다(§11-5) | — |

### 9.2 시드와 결정론

- 변이체 생성, 부트스트랩, 픽스처 실행 순서 섞기에 쓰는 난수는 `experiments/*.yaml`의 `seed`로 고정한다.
- 리소스 이름은 시드에서 결정적으로 만든다. 무작위 접미사를 붙이지 않고, `random_*` provider도 쓰지 않는다.
- 백엔드 B(Moto)는 시작할 때 `/moto-api/seed`에 실험 시드를 넣어 ID 생성을 결정적으로 만든다 ✅(endpoint 존재 확인). 다른 백엔드가 만드는 ID(ARN, 리소스 ID)는 비결정적일 수 있다. 그래서 판정과 보고서에는 이 프로젝트가 붙인 논리 ID만 쓴다.
- **시간 의존 항목 처리(결정)**
  - server mode 백엔드(A·B·C)에서 시간을 기다리지 않는다.
  - Moto는 in-process 모드에서 시간 고정 라이브러리로 생성일을 조작해 판정할 수 있다. 이런 항목은 `E-inproc`로 분류한다(§5.1).
  - LocalStack 4.14.0: 지원되는 시계 조작·생성일 주입 수단이 없다 ✅. 소스 트리에 `freezegun`·`time_machine`·`faketime`이 없고, 시간 관련 설정 변수가 없다. 내부 endpoint(`/_localstack/{info,init,plugins,config,diagnose,usage,health,swagger}`)에도 없다. init hook(`.py`)이 같은 프로세스에서 실행되므로 Moto 백엔드 객체의 생성일을 바꿀 수는 있어 보인다 🔶(문서화되지 않음, 시험하지 않음). 이 방법은 에뮬레이터 내부를 고치는 것이라 E 판정에 쓰지 않는다. v0.2에서 편차 조사용으로만 시험한다.
  - Floci 2.5.0: 시계 조작 기능을 찾지 못했다 ✅(`ClockProducer`가 `Clock.systemUTC()`를 반환하고, 시간 관련 설정 키와 관리 endpoint가 없다). 문서화되지 않은 경로까지 없다고 단정하지는 않는다.
  - 덧붙여 LocalStack 4.14.0에서는 IAM 액세스 키의 마지막 사용 시각이 Moto가 처리한 요청에서만 갱신된다 ✅(`moto/core/responses.py`의 `mark_account_as_visited`). native 서비스(S3, KMS, SNS, CloudWatch) 호출로는 갱신되지 않는다. 미사용 자격 증명 항목의 편차 카탈로그에 기록한다.
  - 그래서 시간 의존 항목은 A·C에서 `E`가 될 수 없다. Moto in-process로 되면 `E-inproc`, 아니면 `R`로 분류한다(결정).
  - RAC는 시간 항목을 포함한 값과 제외한 값을 모두 보고한다(§6.1).

### 9.3 실행 매니페스트

모든 실행은 `results/<run_id>/manifest.json`을 남긴다. 담는 내용:
- §9.1 값 전부와 이미지 digest(또는 소스 빌드 digest)
- git 커밋(저장소 생성 후)
- 픽스처 해시
- 실행 명령
- 시작·종료 시각
- 호스트 정보
- 사전 등록 태그(`prereg-v0.1`)

보고서의 모든 수치는 run_id로 추적할 수 있어야 한다.

### 9.4 CI

- CI는 무계정 백엔드 A·B(그리고 v0.2 이후 C)만 쓴다. 토큰이 필요한 백엔드 D는 CI 기본 경로에 넣지 않는다.
- v0.2 구현: push마다 도는 `ci.yml`의 테스트에는 Moto(in-process 서버)를 쓰는 런타임 검사·가드 테스트가 들어간다(OpenTofu·Docker가 필요한 테스트는 건너뜀). 전체 런타임 실험은 무거워서 수동 실행 `runtime.yml`(`workflow_dispatch`)에만 두었다. 이 job은 `B-moto-pypi`로 같은 커밋을 두 번 실행하고 비교 대상 4개 파일을 `cmp`로 비교한다(구현 리뷰 m-08). 단계마다 30분 제한을 둔다. Docker 백엔드는 시간 때문에 넣지 않았다. 이 수동 job은 **GitHub에서 아직 한 번도 돌지 않았다.**
- v0.3 구현: `ci.yml`에 `install-and-scan` job을 더했다. 체크아웃을 `uv tool install`로 설치하고 저장소 밖 디렉터리에서 커밋된 plan을 `abt scan iac`로 점검해 종료 코드(1), HTML·SARIF 생성, `--print-iam-policy`와 `docs/iam-policy.json`의 일치를 확인한다. 공개 모듈 예제 점검과 `abt verify account`는 provider·모듈을 내려받으므로 수동 `verify.yml`에만 두었다. 이 수동 job도 **GitHub에서 아직 돌지 않았다.** 모든 action은 커밋 SHA로 고정하고 테스트가 이를 확인한다.
- 같은 커밋에서 두 번 실행해 판정 벡터가 같은지 검사한다(§6.5).
- `releases/`로 승격하기 전에 CIS 문구 검사(§3.4-2)를 돌린다.

## 10. 언어와 의존성 선택 근거

**정책 언어: Rego (OPA/Conftest)**

| 근거 | 설명 |
|---|---|
| 과제 요구와 표준성 | policy-as-code의 사실상 표준 중 하나다. Apache-2.0이고 ✅ 활발히 유지보수된다 ✅ |
| 정책 단위 테스트 | `opa test`로 정책 자체의 단위 테스트를 쓸 수 있다(일반 지식) |
| 입력 형식 | plan JSON을 바로 입력으로 받는다. HCL 파서 차이에 영향을 받지 않는다 |
| 문법 버전 | OPA v1.0.0(2024-12-20)부터 모든 규칙 정의에 `if`를, 다중 값 규칙에 `contains`를 쓰는 것이 필수다 ✅(v1.0.0 릴리스 노트). 정책은 v1 문법으로만 쓴다 |

**오케스트레이터·런타임 테스트·채점: Python 3.12+ (pytest + boto3)**

| 근거 | 설명 |
|---|---|
| 비교 도구와 같은 언어 | Checkov, Prowler, Moto가 Python이다 ✅(저장소 확인). 같은 환경에서 버전을 고정하기 쉽다 |
| endpoint 전환 | boto3는 `endpoint_url`과 `AWS_ENDPOINT_URL` 환경 변수로 백엔드를 바꿀 수 있다(일반 지식. Prowler도 같은 변수를 읽는다 ✅). Moto는 in-process 모드도 있어서 시간 의존 항목(E-inproc)과 빠른 단위 테스트에 쓸 수 있다 |
| 통계·보고 | 신뢰구간, 검정, 표 생성을 같은 언어로 처리한다 |

**IaC 실행기: OpenTofu(MPL-2.0)**. Terraform(BUSL-1.1)은 호환성 확인용 선택 경로로만 둔다 ✅.

**검토했지만 기본으로 고르지 않은 대안**

- **Terratest(Go)**: 배포 후 검증의 대표 도구이고 Apache-2.0이다 ✅. 기본으로 고르지 않은 이유는 세 가지다.
  - 런타임 테스트를 Go로 쓰면 오케스트레이터(Python)와 언어가 둘로 갈린다.
  - 비교 도구들과 같은 환경으로 버전을 고정하기 어렵다.
  - 런타임 테스트는 "배포 → API 조회 → 단언" 구조라 pytest로 충분하다.

  다만 Terratest로 구현한 **추가 변형(variant)**을 받을 수 있도록 판정 레코드 형식(§8.1)을 언어 중립으로 정의한다.
- **tflocal**: 아카이브됐다 ✅. provider `endpoints` 블록을 직접 생성하는 작은 모듈로 대체한다.
- **cfn-guard**: CloudFormation 지원으로 확장할 때 정적 정책의 두 번째 구현으로 검토한다(v0.6+).

## 11. 윤리와 안전

1. **허가된 대상만**: 기본 실험은 로컬 에뮬레이터에서만 돈다. 실제 AWS를 대상으로 하는 경로(E6)는 사용자 소유 샌드박스 계정에서, 명시적 플래그와 계정 ID 허용 목록과 비용 상한이 모두 있을 때만 실행한다(§7.5). 제3자 계정, 공개 인터넷 자산, 남의 클라우드 리소스를 스캔하는 기능은 만들지 않는다. v0.3의 `abt scan account`는 사용자가 자기 자격 증명으로 자기 계정을 읽기 전용으로 점검하는 도구 기능이다(§11-10). 이 프로젝트는 그 기능을 실제 계정으로 검증하지 않고 로컬 에뮬레이터로만 검증한다.
2. **실데이터 금지**: 실제 자격 증명, 실제 계정 ID, 비공개 IaC 저장소, 실제 계정의 스캔 결과를 쓰지 않는다. v0.3 실사용 검증은 공개 오픈소스 Terraform 모듈 예제(버전 고정, 저장소에 복사하지 않음)만 쓴다. 에뮬레이터용 자격 증명은 `test`/`test` 같은 더미 값으로 고정한다. 저장소에 실제 형식의 액세스 키 문자열을 넣지 않는다(secret 스캐너 오탐도 피한다).
3. **자격 증명 누출 방지**: 오케스트레이터는 실행 전에 환경 변수와 `~/.aws` 설정을 무시하도록 격리한다(`AWS_CONFIG_FILE=/dev/null`, `AWS_SHARED_CREDENTIALS_FILE=/dev/null`, 명시적 endpoint 강제). endpoint가 AWS 공용 도메인을 향하면 실행을 중단하는 가드를 둔다. **이 격리와 가드는 Prowler·Checkov 같은 하위 프로세스에도 똑같이 적용한다.** 하위 프로세스 환경 변수를 화이트리스트로 구성하고 `AWS_ENDPOINT_URL`을 에뮬레이터 주소로 강제한다. Prowler의 STS 외 클라이언트는 `endpoint_url`을 지정하지 않으므로 botocore가 이 변수를 적용한다 ✅(코드 판독). 하지만 실제 실행으로는 확인하지 않았다. 그래서 v0.3에서 Prowler 실행 중 외부 네트워크 접속을 차단한 상태(컨테이너 네트워크 격리 또는 방화벽)로 공용 endpoint 호출이 0건인지 검증한다.
4. **위반 구성은 연구용 픽스처다**: 변이체는 일부러 안전하지 않게 만든 구성이다(공개 버킷, `0.0.0.0/0` 등). README와 픽스처 디렉터리에 "실제 환경에 적용 금지" 경고를 둔다. 실계정 경로에서는 위험 변이체 차단 목록을 적용한다.
5. **아카이브된 이미지 위험**: 백엔드 A는 더 이상 보안 패치를 받지 않는다 ✅.
   - **에뮬레이터 컨테이너(A·B·C·D)**에는 다음 규칙을 적용한다.
     - 루프백에만 바인딩한다.
     - 외부 포트를 노출하지 않는다.
     - **호스트 Docker 소켓을 마운트하지 않는다.**
     - 컨테이너 내부 Lambda 실행처럼 Docker 소켓이 필요한 기능은 쓰지 않는다.
   - 오케스트레이터는 호스트에서 compose로 에뮬레이터를 띄운다. 오케스트레이터를 컨테이너로 실행하는 선택 경로에서도 에뮬레이터 기동은 호스트 compose에 맡긴다. 오케스트레이터 컨테이너에 Docker 소켓을 넘기지 않는다.
6. **라이선스 존중**: CIS 본문을 재배포하지 않는다(§4.4). LocalStack 이미지를 쓰는 사람은 그 이용 조건을 각자 확인해야 한다고 문서에 명시한다.
7. **v0.2 런타임 안전장치(구현)**: 실제 AWS로 요청이 나가지 않게 세 겹으로 막는다. 모두 테스트가 있다(`tests/test_runtime_guard.py`, `tests/test_runtime_e2e.py`, `tests/test_runtime_docker.py`).
   - endpoint 허용 목록: 에뮬레이터 endpoint는 `http://<루프백>:<포트>`만 허용한다(`guard.check_loopback`). AWS 도메인 차단 목록이 아니라 허용 목록이다.
   - 로컬 egress gate(`src/abt/egress.py`): `tofu apply`와 boto3의 유일한 HTTP(S) 프록시다. 에뮬레이터 주소(와 S3 Control이 붙이는 12자리 계정 접두사)만 에뮬레이터로 전달하고, 나머지 요청과 모든 TLS 터널(CONNECT)은 403으로 거부하고 기록한다. 거부 건수는 보고서에 남는다.
   - boto3 클라이언트는 `guard.client`로만 만든다. 가짜 자격 증명, 설정 파일 무시, gate 필수, 그리고 모든 핸들러 뒤에 도는 before-send 훅이 루프백이 아닌 URL을 거부한다.
   - `tofu apply`용 provider 설정은 작업 디렉터리에 새로 쓴다. fixture가 쓰는 모든 리소스 타입이 endpoint override가 있는 서비스에 속하는지 apply 전에 확인한다.
   - 컨테이너: digest로만 실행, `127.0.0.1`에만 포트 게시, Docker 소켓·볼륨 마운트 없음, `--cap-drop ALL`, `no-new-privileges`, 읽기 전용 루트, 이름 접두사 `abt-emu-`(정리 대상 식별). 컨테이너는 포트 게시 때문에 기본 bridge 네트워크에 붙는다. 컨테이너 쪽 외부 접속은 **막지 않고 측정만 한다**(구현 리뷰 m-09). fixture마다 검사가 끝난 뒤 `docker exec <이름> cat /proc/net/{tcp,tcp6,udp,udp6}`로 컨테이너의 소켓 표를 읽고, 원격 주소가 루프백·사설·링크 로컬 범위 밖인 것을 `scores.json`의 `runtime.container_egress`와 보고서에 적는다(사설 주소 쪽은 임시 포트가 섞여 `manifest.json`에만 둔다). 표본이라 한계가 있다. TCP는 그 시점에 열려 있거나 최근 60초 안에 닫힌(TIME_WAIT) 연결까지 보이지만, 끝난 짧은 UDP 교환(DNS 조회 하나 등)은 보이지 않는다. 막는 방법(`--internal` 네트워크와 호스트 쪽 전달)은 포트 게시와 맞지 않아 넣지 않았다 ⚠️.
   - **사고 기록(2026-11-30, 개발 중)**: 가드 테스트를 처음 작성할 때, 테스트가 이미 가드 훅을 통과한 요청의 URL을 `https://sts.amazonaws.com/`으로 바꾸도록 짰고, 그 클라이언트에는 프록시가 없었다. 그 결과 가짜 키(`testing`)로 서명한 STS `GetCallerIdentity` 요청 1건이 실제 AWS로 나갔고 `InvalidClientTokenId`로 거부됐다. 계정·자격 증명은 관련되지 않았다. 원인은 (1) 훅이 다른 핸들러보다 먼저 돌 수 있었고 (2) 프록시가 선택 사항이었던 것이다. 고친 점: 훅을 가장 덜 구체적인 이벤트에 `register_last`로 등록, gate를 필수 인자로 변경, 가드 테스트는 `.invalid` 호스트만 쓰고 훅을 일부러 끈 상태에서도 gate가 막는지 확인.
8. **편차 보고의 책임**: 에뮬레이터 편차를 발견하면 해당 프로젝트에 공개 이슈로 알린다. 보안 취약점 성격이면 각 프로젝트의 SECURITY 정책을 따른다.
9. **생성 AI 사용 공개**: §3.4.
10. **v0.3 사용자 점검 기능의 안전장치(구현)**: 실제 계정과 사용자 코드에 쓰는 기능이라 다음을 코드로 강제하고 테스트한다(`tests/test_scan_account.py`, `tests/test_scan_iac.py`).
   - `abt scan account`: boto3 클라이언트마다 `before-call` 훅이 (서비스, 연산) 쌍을 허용 목록(`src/abt/readonly.py`, 48개 연산, IAM 권한 47개)과 대조하고, 없으면 서명·전송 전에 `ReadOnlyViolation`으로 멈춘다. 목록은 이름이 Get/List/Describe/Head인 연산과 `iam:GenerateCredentialReport`(보고서 생성 요청. 계정 설정을 바꾸지 않음)뿐이며 테스트가 이를 확인한다. 최소 권한 IAM 정책(`docs/iam-policy.json`, `--print-iam-policy`)은 같은 목록에서 만들고, 테스트가 둘이 같은지 본다. 실행 전에 계정 ID·주체 ARN·리전을 보여 주고 확인을 받는다(`--yes` 없이 터미널이 아니면 시작하지 않음). 자격 증명은 boto3 기본 체인이 찾으며 abt는 저장하지 않는다. 에뮬레이터 모드(`--endpoint-url`)는 루프백만 허용하고, 가짜 자격 증명과 egress gate를 쓰며, 프로필과 함께 쓸 수 없다.
   - `abt scan iac <dir>`: 사용자 디렉터리를 임시 사본으로 복사하고(로컬 모듈 포함, `.terraform`·state 제외) 원본에는 쓰지 않는다. 사본에 override 파일을 더해 모든 aws provider 블록(alias 포함)에 가짜 자격 증명과 `profile = null`을 넣고 백엔드를 local로 바꾼다. `tofu init`은 코드가 지정한 provider·모듈 출처(레지스트리, git, https)에 gate 없이 직접 접속하고, `tofu plan`은 로컬 Moto 서버를 endpoint로, egress gate를 프록시로 쓴다. **plan은 점검 대상 코드를 실행한다**(provider 바이너리, `data "external"` 프로그램). gate는 프록시를 따르는 HTTP 클라이언트만 막으므로 격리가 아니다(구현 리뷰 v0.3 M-01). 그래서 plan 전에 두 번 검사한다. init 전(오프라인): 디렉터리와 로컬 모듈의 `data "external"`, 저장소 서비스 모듈 출처(`s3::`, `gcs::`, amazonaws.com, googleapis.com). init 뒤 provider 실행 전: 잠금 파일의 provider가 짧은 목록(`iacplan.TRUSTED_PROVIDERS`: hashicorp의 aws, random, null, time, local, cloudinit. plan 중 프로그램을 실행하거나 스스로 연결을 열지 않는 것) 안에 있는지. 걸리면 종료 코드 2로 멈추고 `--trust-code`를 안내한다. 사본에는 `terraform.d/`(암묵적 provider 미러)를 복사하지 않는다. 남는 위험(레지스트리 모듈 안의 모듈 출처, 목록 안 provider 자체)은 README와 SECURITY.md에 적었다. 믿는 코드만 디렉터리로 점검하라고 안내한다. 사용자 환경의 자격 증명·프로필·SSO 캐시는 하위 프로세스에 전달되지 않는다(`guard.isolated_env`). plan은 빈 계정 기준이므로 실제 계정 값에 의존하는 속성은 `unknown`이 되고 정책은 이를 미정으로 둔다.
   - 보고서 HTML은 모든 값을 이스케이프하고 외부 자원을 불러오지 않는다.

## 12. 위험, 한계, 타당성 위협

| 위험·위협 | 설명 | 대응 |
|---|---|---|
| **무계정 LocalStack 단종** ✅ | Community 저장소가 아카이브됐고, 현행판은 토큰이 필요하다 | 마지막 무계정 버전을 digest로 고정하고 소스 빌드 경로를 둔다(A). Moto(B)와 Floci(C)를 병행한다. 토큰 백엔드(D)는 참고용이다 |
| **백엔드 비독립성** ✅ | LocalStack 4.14.0은 `moto-ext`에 의존하고, IAM·STS·Config·EC2 등은 Moto로 처리한다(§7.3 서비스별 표). CloudTrail은 A에 아예 없다. A–B 일치가 공통 결함을 숨길 수 있다 | 계보 표기(`impl_lineage`), 독립 쌍과 공유 쌍 분리 보고, E_strict에 서로 다른 계보 2개 요구, Floci를 필수 후보로 둠(§6.3, §7.3) |
| 에뮬레이터 충실도 | 에뮬레이터에서 "통과"해도 실제 AWS에서는 다를 수 있다. **백엔드 일치 ≠ AWS 충실도** | 결론을 "에뮬레이터 간 합의"로 한정한다. 편차 카탈로그를 만든다. 선택적으로 실계정 보정(E6)을 한다 |
| 백엔드 A 이미지 조건·가용성 | Docker Hub 이미지에 2026-03-23 약관이 적용되는지 불명확하다 ⚖️. 과거 태그를 언제까지 제공하는지도 밝혀지지 않았다 | LocalStack에 서면 확인을 요청하고, 소스 빌드 경로와 OCI 아카이브 보존을 준비한다(§4.4-3, §9.1) |
| 백엔드 A 노후화 | provider 신버전과 호환성이 깨지거나 새 AWS API가 빠질 수 있다 | provider 버전을 함께 고정한다. 호환성이 깨지면 기록한다. B·C 지원 범위로 보완한다 |
| **정답과 정책의 순환성** | 같은 사람이 픽스처와 정책을 쓰면 자기 정책에 유리해진다. v0.1에서 실제로 나타났다: 2.14 변이체가 정책이 보는 경로 안에만 있어 관리자 권한 경로 세 가지 누락을 숨겼다(구현 검토 M-04) | (1) 픽스처·기대 판정을 정책보다 먼저 커밋한다. 다만 커밋 순서는 증명이 아니다(§5.5). (2) push 시점을 분리하는 강화 절차(§5.5). (3) provider 스키마에서 위반 경로를 먼저 열거한다(§5.5). (4) 동치 준수 변형으로 작성 방식 과적합을 측정한다. (5) 외부 기여자 픽스처를 받는다. (6) 한계를 결과에 명시한다 |
| **LLM 학습 데이터 오염** | 작성 보조 LLM이 비교 도구의 구현과 CIS 본문을 학습했을 수 있다. 그러면 클린룸 원칙과 라이선스 경계가 깨지고 비교 도구와의 순환성이 커질 수 있다 | §3.4: 사용 기록, CIS 문구 n-gram 검사, 도구 코드 유사도 검사, 사람의 최종 확정 |
| 비교 도구에 불리한 픽스처 | 픽스처 작성 방식이 특정 도구 정책 구현과 어긋날 수 있다 | 같은 조건을 여러 방식으로 작성한 동치 변형을 두고, 도구별 FPR 원인을 공개한다. 각 도구 측에 결과 검토를 요청한다 |
| 연구자가 만든 대응표 | Checkov·Trivy의 CIS 대응은 연구자가 정한다 | 대응 기준 문서화, 정책보다 먼저 커밋, 2인 κ, 넓은/좁은 대응 두 결과 보고. Claim Gap에서 제외(§6.2) |
| 분류의 주관성 | S-state/S-decl/E/R/M 경계가 모호한 항목이 있다 | 분류 가이드, 다중 레이블, `partial` 표기, 2인 κ 측정 |
| 가설의 자명성 | 임계값을 잘못 잡으면 결과를 보기 전에 가설이 사실상 확정된다 | 가설을 정량 예측으로 쓰고 사전 등록한다(§2.1) |
| CIS 버전 변동 | 7.1.0 이후 개정되면 항목 번호가 바뀔 수 있다 | 버전 고정과 버전 간 crosswalk 유지 |
| CIS 라이선스 해석 | 항목 번호와 요구 조건 서술이 어디까지 허용되는지 불명확하다 ⚖️ | 문구를 복사하지 않고 자체 요약만 쓴다. 도구 출력은 whitelist로 정규화한다. 의문이 생기면 CIS에 문의한다 |
| Prowler 에뮬레이터 동작 | endpoint 전달은 코드로 확인했다 ✅. 리전 열거와 서비스별 검사가 에뮬레이터에서 끝까지 도는지는 실행해 봐야 안다 🔶 | 실행이 불가능한 검사는 `error`로 기록하고 Q_{v,b}에서 뺀다. 결과에 명시한다 |
| 시간 의존 항목 | server mode 백엔드에서 시간 경과를 재현할 수 없다(Moto, LocalStack 4.14.0, Floci 모두 지원 수단 없음 ✅) | `E-inproc` 분류, RAC를 시간 항목 포함/제외 두 가지로 보고 |
| 단일 리전·단일 계정 한계 | "전 리전" 항목을 에뮬레이터에서 완전히 재현하기 어렵다 | `partial`로 표기한다. 리전 수를 늘린 확장 실험은 v0.6+ |
| 표본 크기·검정력 | \|Q_v\|가 수십 개 규모라 검정력이 낮다 | 항목 단위 분석, 신뢰구간 중심 보고, 사전 서술한 한계(§6.6) |
| 실행 시간 | 전체 실행이 수 시간 이상 걸릴 수 있다(추정) | 변경분 실행, 야간 전체 실행, reset API(§7.4) |
| 1인 프로젝트 | 독립 검토자가 부족하다 | v0.4까지 외부 검토자를 모집한다. 그 전 결과에는 "예비"를 표시한다 |

## 13. 로드맵

각 마일스톤의 **완료 기준(DoD)**을 함께 적는다.

### v0.1: 카탈로그와 기반 (정적만)
- CIS 7.0.0 PDF를 구할 수 있는지와 7.1.0 변경점을 확인하고, 버전을 결정한다(§4.1 결정 규칙).
- G0 카탈로그 작성: 전 항목 분류 초안(1인 작성 + 1인 검토), `time_dependent`, `apis`.
- 시간 의존 항목 목록을 확정한다(LocalStack 4.14.0·Floci에는 생성일 주입 수단이 없음을 확인했다, §9.2).
- §7.3 서비스별 계보 표를 `specs/lineage/`로 옮기고, CIS 판정에 쓰는 연산 단위로 세분한다.
- **사전 등록**: §2.1 가설과 판정 기준, |Q_v| 기반 검정력 재계산 결과를 `prereg/`에 쓰고 서명 태그 `prereg-v0.1`로 고정한다.
- OpenTofu와 provider 고정, plan JSON 생성 파이프라인.
- IAM·Storage 섹션의 S-state/S-decl 항목 10개 안팎에 대해 Rego 정책과 `opa test` 작성.
- 해당 항목의 G1/G2 픽스처: **항목당 |N_q| ≥ 3, |P_q| ≥ 2**. 영향 항목 집합 자동 계산.
- 채점기(§6.1, §6.2: 판정 처리 규칙 포함)와 실행 매니페스트.
- 기준선 B0과 B1(Checkov, 대응표는 정책보다 먼저 커밋).
- §3.4의 CIS 문구 검사와 AI 사용 기록 규칙을 CI에 넣는다.
- 선행 연구 본문 정독과 dblp·ACM DL 보강 검색, 사전 공개본 게재 여부 재확인(§4.3).
- **DoD**: 두 가지를 모두 만족한다.
  - `abt run experiments/v0.1-static.yaml` 한 번으로 커버리지와 정확도 보고서가 나오고, 다시 실행해도 같은 수치가 나온다.
  - 대상 항목이 모두 최소 픽스처 수를 충족한다.

#### v0.1 구현 현황 (2026-11-29)

| 계획 항목 | 상태 | 실제 구현과 설계의 차이 |
|---|---|---|
| CIS 버전 결정 | **보류** | PDF를 구하지 못해 결정 규칙을 끝내지 못했다. 7.0.0을 잠정 유지하고 근거를 `specs/cis/VERSION`에 적었다 |
| G0 카탈로그 | **부분** | 70개 항목 파일. 분류는 1인 초안이고 **2인 검토는 하지 않았다**. 4개 항목(2.1.2~2.1.4, 6.8)은 주제를 확인하지 못해 미분류다. 구현한 11개 항목에만 `condition`, `iac_watch`, `apis`, `impl_lineage`가 있다. §5.1의 `specs/cis/v7.0.0/<id>.yaml` 구조를 따른다 |
| 시간 의존 항목 목록 | 완료(초안) | `time_dependent: true`는 2.7, 2.11, 2.12 |
| `specs/lineage/` | **미구현** | 서비스별 계보는 각 항목의 `impl_lineage`에만 있다 |
| 사전 등록 | **초안만** | `prereg/v0.1.md`. 서명 태그 `prereg-v0.1`은 소유자가 만든다. v0.1의 \|Q_v\|=11에서 Wilson 반폭은 0.254다 |
| OpenTofu·provider 고정, plan JSON | 완료 | `tools.lock.json`(OPA·OpenTofu SHA-256), `fixtures/_provider/.terraform.lock.hcl`. **설계와 달리 plan JSON을 `.work/`가 아니라 fixture 옆에 커밋한다.** 테스트를 오프라인으로 돌리기 위해서다. `fixtures/plans.lock.json`이 입력 해시를 기록하고 `abt fixtures verify`가 대조한다 |
| Rego 정책과 `opa test` | 완료 | 11개 항목(IAM 2.8, 2.9, 2.13, 2.14, 2.16, Storage 3.1.1, 3.1.4, 3.2.1, 3.2.2, 3.2.3, 3.3.1), 테스트 52건. **설계와 달리 Conftest 대신 `opa eval`을 직접 쓴다**(의존성 1개 감소). 디렉터리는 섹션별이 아니라 `policies/cis_7_0/i<id>.rego`, 테스트는 `policies/test/`다. 설정에서 생략된 속성은 문서화된 AWS 기본값으로 판정한다(구현 검토 M-03). 2.14는 provider 스키마에서 뽑은 정책 연결 경로 13개를 모두 본다(M-04) |
| G1/G2 픽스처 | 완료 | 53개(준수 14, 단일 위반 변이체 39. 39번째 `s3/m-tls-principal-scoped`는 v0.2 구현 리뷰 M-01로 추가). 모두 \|N_q\|≥3, \|P_q\|≥2, 연산자 2종 이상. 숫자 항목은 경계 쌍 포함. **변이체는 손으로 썼다.** 연산자 자동 적용기와 `specs/mutations/operators.yaml`은 미구현이고, 연산자 이름만 `expected.yaml`에 기록한다. 디렉터리는 §8.2의 `baseline/`·`mutants/` 대신 `fixtures/<family>/<fixture>/`다. 준수 fixture는 스키마상 `pass`/`na`만 가질 수 있고, 검토 문제가 있으면 `abt run`이 멈춘다(m-01) |
| 영향 항목 집합 | 완료(방식 조정) | §5.3은 연산자 기록으로 계산한다고 했다. v0.1은 부모 fixture와 변이체의 plan diff를 카탈로그 `iac_watch`와 대조해 후보 C(x)를 자동 계산하고, 사람이 검토한 `expected.yaml`의 `fail`과 교집합을 I(x)로 쓴다. 후보에 검토되지 않은 항목이 있거나, 변화로 설명되지 않는 `fail`이 있으면 테스트가 실패한다. v0.1에는 다중 위반 변이체가 없다 |
| 채점기·매니페스트 | 완료(일부 제외) | 구현: VDR, FPR, Abstain, VDR·FPR의 error→fail 민감도, Q_v(도구별: 대응 검사가 없는 항목은 `not covered`로 분리, 구현 검토 M-01), 공통 Q_v 비교표, VC, VC^0.9, micro 평균, VDR_multi, Wilson, 항목 군집 부트스트랩 10,000회, 도구 간 항목 쌍체 VDR 차이의 부트스트랩 구간과 정확 부호 검정, Holm 보정, partial 0.5 가중 커버리지, 섹션·Level별 커버리지 분해(M-08). **미구현**: McNemar(설계상 참고용 보조), 정확도 지표의 섹션·Level별 분해, 백엔드·계보별 분해(런타임 없음). 커버리지는 초안 분류 기준이며, `E`를 측정하지 않았으므로 RAC는 S-state만 센다. run_id는 정답·대응표·코드·실행한 바이너리 해시까지 포함한 입력 전체의 해시이고, 같은 run_id에 다른 결과를 덮어쓰지 않는다(B-01). 판정 레코드 필드는 §8.1과 조금 다르다: `lineage`·`duration_ms`를 빼고 `resource_logical_ids`·`check_ids`(목록)를 쓴다 |
| 기준선 B0, B1 | 완료 | B1 Checkov 3.4.11은 선택 extra다. 대응표는 정책보다 먼저 커밋했다(2인 작성·κ는 v0.4). Checkov 실패는 `error`로 기록한다(M-02). 무네트워크 실행은 CI job이 `docker run --network none`으로 확인하도록 만들었지만 **아직 CI에서 돌지 않았다**. 개발 환경에서는 macOS 네트워크 차단 샌드박스로 확인했다(m-11) |
| CIS 문구 검사 | 완료 | `abt check-cis-text --fetch-prowler-reference`가 고정된 Prowler 5.53.0 매핑을 내려받아(SHA-256 확인, `.work/`에만 저장) CIS 필드를 참조로 쓴다. CI도 이 방식으로 실제 검사한다(m-06). 12단어 일치 0건 |
| AI 사용 기록 | 파일로 대체 | 소유자 규칙으로 커밋 트레일러를 쓰지 않는다. `docs/ai-use.md`에 커밋 단위로 기록하고, 첫 두 커밋은 소급 기록했다. CI 검사는 하지 않는다 |
| 도구 코드 유사도 검사(§3.4-3) | **미구현** | 도구를 아직 고르지 않았다 |
| 선행 연구 정독 | **미완** | §4.3 표는 서지 확인 수준이다 |

v0.1 DoD 판정: 두 조건 모두 만족한다(같은 입력에서 `report.md`·`scores.json`·`verdicts.jsonl`이 바이트 단위로 같고, 11개 항목 모두 최소 수량 충족). 다만 위 표의 **보류·부분·미구현** 항목은 v0.2 착수 전에 처리할 일로 넘긴다.

**v0.1 측정에서 나온 사실(구현 검토 반영 후)**: ours-static이 정답과 다른 판정은 1건이다. 생략된 EFS `encrypted`(3.3.1)는 CreateFileSystem 문서에 기본값이 없어 정적으로 판정할 수 없다(`na`). 첫 판에서 "plan 시점에 값이 정해지지 않아 정적으로 판정할 수 없다"고 적은 5건 중 4건은 사실 **정책이 판정하지 않은 것**이었다(구현 검토 M-03). 생략된 `password_reuse_prevention`(AWS 기본값 0), Aurora 인스턴스의 생략된 `publicly_accessible`(CreateDBInstance 기본값 규칙 2건), 데이터 소스로 만든 정책 문서(설정식에 상수로 있음)가 그렇다. 지금은 모두 판정한다. Checkov는 생략된 2.9를 위반으로 판정해 처음부터 맞혔다. 이 차이는 v0.2 런타임 판정과 비교할 첫 대상이다.

### v0.2: 에뮬레이터 런타임
- 백엔드 A(digest와 소스 빌드)와 B(Moto, seed 설정)의 어댑터, endpoint override, 상태 초기화.
- 백엔드 C(Floci) 평가를 시작하고 사용 가능 여부를 판정한다.
- 런타임 테스트(pytest + boto3) 1차 집합. Deploy Success와 Attribute Support 측정. 계보별 일치율과 κ.
- 에뮬레이터 안전 설정(루프백 바인딩, Docker 소켓 미마운트, 자격 증명 격리 가드).
- LocalStack 이미지 이용 조건 문의를 보낸다(§4.4-3).
- **DoD**: 세 가지를 모두 만족한다.
  - A·B(·C)에서 같은 픽스처를 돌려 백엔드별 판정과 편차 카탈로그가 나온다.
  - "픽스처당 평균 시간 × 픽스처 수 = 예상 전체 실행 시간" 실측표가 보고서에 들어간다.
  - 소스 빌드 이미지의 재현 여부가 기록된다.

#### v0.2 구현 현황 (2026-11-30)

| 계획 항목 | 상태 | 실제 구현과 설계의 차이 |
|---|---|---|
| 백엔드 B(Moto) 어댑터, endpoint override, 상태 초기화 | 완료 | 두 형태: `B-moto-pypi`(`uv.lock`)와 `B-moto-docker`(digest). fixture마다 `/moto-api/reset`과 `/moto-api/seed`. AWS 관리형 정책 로드(`MOTO_IAM_LOAD_MANAGED_POLICIES=true`)를 켠다. 설계의 `tofu destroy`는 하지 않는다(reset으로 대체) |
| 백엔드 A(LocalStack 4.14.0, 소스 빌드) | **미구현** | 이번 범위에서 빼고 Moto와 Floci를 먼저 했다. 이용 조건 문의(§4.4-3)도 보내지 않았다 |
| 백엔드 C(Floci) 평가 | 완료(사용 가능 판정) | `floci/floci:2.5.0` digest 고정. 이전 커밋의 전체 실행에서 52개 중 51개, 지금 표본에서 28개 중 27개 apply(나머지 1개는 fixture 한계). reset API가 없어 컨테이너를 교체한다(host 포트 고정). 이미지 진입점 대신 uid 1001:0으로 직접 실행. 관찰된 편차: `ListPolicies(OnlyAttached)` 필터 무시, 새 버킷의 퍼블릭 액세스 차단 기본값, Aurora 인스턴스 `PubliclyAccessible` 기본값. **판정: v0.2 항목 범위에서 쓸 수 있다.** 따라서 §15 열린 질문 4는 이 범위에서는 해소, 다른 서비스(CloudTrail, Config)는 미확인 |
| 런타임 테스트 1차 집합 | 완료(방식 조정) | 설계는 "pytest + boto3"였지만 검사는 `src/abt/runtime_checks.py`의 함수이고 `abt runtime run`이 호출한다. pytest는 검사 자체를 검증한다(손으로 만든 상태). 정적과 같은 11개 항목. 런타임 검사는 계정 전체를 보므로, fixture가 관리하지 않는 계정 수준 설정(암호 정책 없음)도 판정한다 |
| Deploy Success, Attribute Support | 완료 | Attribute Support는 해당 리소스가 없어 값을 읽을 일이 없던 호출(`not exercised`)을 분모에서 뺀다. 응답에 속성 키가 없으면 `unsupported`(구현 리뷰 M-02 이후) |
| Q_{v,b}와 배포 조건부 정확도 | 완료(구현 리뷰 M-02 이후) | 처음 구현은 모든 백엔드에 11개 항목을 그대로 써서 §6.2와 달랐다. 이제 런타임 도구마다 AttributeSupport=1인 항목으로 한정한다(`scores.json`의 `runtime.Q_v_b`). apply 실패를 뺀 정확도는 `runtime.accuracy_deployed`에 따로 둔다 |
| 계보별 일치율과 κ | 완료 | Static–Runtime agreement, 백엔드 쌍 agreement와 κ, comparable rate. 쌍을 계보로 shared/independent로 나눈다. **E_strict/E_lenient 항목 판정은 미구현** |
| 편차 카탈로그 | 완료 | `deviations.json`. 사람 판정 양식(`abt runtime adjudication-form`)과 절차(`docs/adjudication.md`)는 만들었고 **판정은 하지 않았다** |
| 실행 시간 실측표 | 완료 | `timing.md`. 병렬 작업자(백엔드별 독립 인스턴스)와 백엔드 동시 실행을 넣었다. 30분 상한(`time_cap_seconds`). 상한에 걸리면 끝난 fixture는 남기고 나머지는 `error`(`not run: time cap reached`)로 기록한 뒤 실행을 **미완(incomplete)**으로 표시한다(종료 코드 2). apply 제한 시간은 남은 시간을 넘지 않는다(구현 리뷰 m-06) |
| 안전 설정 | 완료 | §11-7 |
| 소스 빌드 이미지 재현 여부 | **미구현** | 백엔드 A가 없음 |

v0.2 DoD 판정: 첫째(A·B·C에서 판정과 편차 카탈로그)는 **B·C로만** 충족한다. 둘째(실측 시간표)는 충족한다. 셋째(소스 빌드 재현 기록)는 충족하지 못했다.

**v0.2 측정 결과(2026-11-30, 커밋 `d041efd`, 컨테이너 한 번에 하나)**. 결과 파일은 `releases/v0.2.0/`에 보존했다(§9.3: 모든 수치는 run_id로 추적).

| 지표 | B-moto-pypi, 53개 전체 | B-moto-docker, 46개 표본 | C-floci-docker, 28개 표본 |
|---|---|---|---|
| run_id | `v0.2-runtime-18fdb06c4cae` | `v0.2-runtime-docker-sample-ed14c969ace9` | `v0.2-runtime-floci-sample-13500c53e4fb` |
| 실행 시간(작업자) | 368초 (4) | 887초 (1) | 1,086초 (1) |
| Deploy Success | 0.89 (47/53) | 0.96 (44/46) | 0.96 (27/28) |
| \|Q_v\| / \|Q_v,b\| | 11 / 11 | 8 / 11 | 4 / 11 |
| VC ours-runtime (ours-static) | 0.82 (9/11) (0.91) | 1.00 (8/8) (0.88) | 0.75 (3/4) (0.75) |
| macro VDR / FPR (runtime) | 0.87 / 0.00 | 1.00 / 0.00 | 0.92 / 0.00 |
| 배포 조건부 VC | 1.00 (8/8) | 1.00 (7/7) | 0.67 (2/3) |
| Static–Runtime agreement | 1.00 (91/91), κ 1.0 | 1.00 (82/82), κ 1.0 | 0.89 (40/45), κ 0.76 |
| egress gate 거부 / 컨테이너 외부 상대 | 0 / — | 0 / 0 (46회 표본) | 0 / 0 (28회 표본) |
| 편차 | 16 (전부 apply 실패) | 4 (전부 apply 실패) | 6 |
| fixture당 평균 시간 | 25.5초 | 19.2초 | 38.7초 |

- 표본의 Q_v는 그 표본으로 최소 수량을 채운 항목뿐이라, 열끼리 VC를 비교하면 안 된다. Floci 표본에서 2.14는 Q_v 밖이라 2.14 오탐이 FPR에 들어가지 않는다(agreement와 편차에는 들어간다).
- Floci 2.14: `ListPolicies(OnlyAttached=True)`가 필터를 무시해, IAM 자원이 없는 fixture에서도 `AdministratorAccess`와 `AWSMcpServiceActionsFullAccess`가 연결된 것으로 보인다(모든 fixture에서 fail). 후자의 문서(`Allow * *` + `aws:IsMcpServiceAction` 조건)는 AWS 관리형 정책 참조(v3, 2026-11-30 확인)와 같다. 두 검사 모두 Condition을 보지 않아 full admin으로 센다(카탈로그 `partial`). 편차 후보는 필터 하나다(구현 리뷰 m-01).
- Moto의 apply 실패 5건(RDS 인스턴스 2개 이상)은 Moto가 모든 DB 인스턴스에 같은 `DbiResourceId`를 주기 때문이다(`moto/rds/models.py`의 상수, 5.2.6). Floci에서는 apply된다.
- 결정성(§6.5): 같은 커밋을 저장소와 새 clone에서 실행해 4개 파일을 비교한다. `aa28bdd`의 새 clone에서 위 세 실행이 같은 run_id를 냈고 `releases/v0.2.0/`의 4개 파일과 모두 바이트 단위로 같았다. `B-moto-pypi`를 같은 clone에서 두 번 돌린 결과도 같았다(§9.4 수동 job과 같은 절차). 경과: `433c290`과 `253bc40`에서 `B-moto-pypi` 전체, `5813afb`에서 Moto 이미지 표본(당시 45개)과 Floci 표본(당시 27개)이 바이트 단위로 같았다. 세 백엔드 동시 실행(`918f2fe`)에서는 판정 2,288건 중 2,286건이 같았고, 다른 2건은 Floci 읽기 제한 시간 초과였다. 출력에 섞인 에뮬레이터 ID는 `367614e`에서 지웠다. **세 백엔드 동시 실행의 결정성은 그 뒤 다시 확인하지 않았다** ⚠️. 작은 표본은 테스트가 매번 확인한다(`tests/test_runtime_e2e.py`).
- 이전 커밋 참고값(커밋 `918f2fe`, run `v0.2-runtime-8584ec696ea3`, 52개 fixture, 세 백엔드 동시 21분, **결과 파일 미보존**, 그 뒤 검사·채점 규칙이 바뀜): Deploy Success Moto 0.88 (46/52), Floci 0.98 (51/52). VC Moto 0.82, Floci 0.73. Floci FPR 0.09. Static–Runtime agreement Moto 1.00 (89/89), Floci 0.92 (96/104). Moto 두 형태 1.00 (166/166, 공유 구현). Moto 대 Floci(독립) 0.96 (159/166), κ 0.90. 이 값들은 HEAD에서 재현하지 않았으므로 근거로 쓰지 않는다(구현 리뷰 M-04).
- 운영 위험: 개발 기기의 Docker VM(다른 작업과 공유)이 두 번 30분 안팎 응답하지 않았다. 백엔드 기동 실패와 컨테이너 삭제 실패는 실행을 멈추지 않고 결과에 기록한다. 처음에는 실행 도중의 reset(Floci 컨테이너 교체) 실패가 실행 전체를 멈췄다(구현 리뷰 M-03). 이제 그 fixture는 `fixture aborted`, 같은 작업자의 남은 fixture는 `not run`으로 기록하고 그 작업자만 멈춘다. 다른 작업자와 백엔드는 계속 돈다. 이런 실행은 미완으로 표시된다.
- 실행 시간 추정(§7.4): 350개 fixture면 직렬로 Moto 약 2.5시간, Floci 약 3.8시간. 작업자 4개면 Moto 약 0.6시간. §7.4의 9~18시간 추정보다 짧다. RDS apply가 fixture당 약 85초로 가장 느리다(provider 대기 시간).
- v0.1의 EFS `encrypted` 생략 건은 Moto와 Floci 모두 암호화하지 않은 파일 시스템을 만든다. provider가 값을 보내지 않으므로 두 에뮬레이터의 기본값일 뿐 AWS 근거가 아니다.

### v0.3: 실사용 경로 (2026-12-02 소유자 지시로 변경)
원래 v0.3(비교 도구 확대: Prowler B3, Trivy B2, Security Hub crosswalk B4, Claim Gap)은 v0.4로 미룬다. v0.3은 외부 사용자가 **자기 코드와 자기 계정**에 바로 쓰는 경로를 만든다.
- `abt scan iac`: 디렉터리(임시 사본을 로컬 Moto 대상으로 plan), plan JSON, state JSON 입력. child module과 인스턴스 키를 따라가는 plan 라이브러리. 정책 12개 추가(4.1, 4.2, 4.3, 4.5, 4.6, 4.7, 6.1.1, 6.2, 6.3, 6.4, 6.5, 6.7).
- `abt scan account`: 읽기 전용 허용 목록을 코드로 강제(§11-10), 33개 항목.
- 출력: Markdown, 단일 HTML, JSON, SARIF 2.1.0, 종료 코드 규약.
- 설치: `uv tool install`로 설치한 도구가 저장소 밖에서 동작.
- 검증: 실제 공개 Terraform 모듈 예제(버전 고정)를 iac 모드로, 데모 계정을 Moto·Floci에 apply해 계정 모드로 끝까지 실행. 실제 AWS 계정에서는 검증하지 않는다.
- 연구 쪽: Floci 53개 전체와 Moto 대 Floci 독립 쌍 일치, E_strict/E_lenient 판정(§7.3), 중단 후 이어 가기.
- **DoD**: 새 clone에서 README의 설치 명령과 "내 데이터로 써 보기"가 그대로 동작하고, 실사용 검증 결과(대상, 버전, 명령, 출력 일부)가 문서에 있다.

#### v0.3 구현 현황 (2026-12-03)

| 계획 항목 | 상태 | 실제 구현과 설계의 차이 |
|---|---|---|
| `abt scan iac` | 완료 | 디렉터리(`*.tf`, `*.tf.json`)·plan JSON·state JSON. 디렉터리는 plan 전 검사를 통과해야 plan한다(§11-10, `--trust-code`). SARIF 경로는 git 작업 트리 기준. 정책 23개 항목(기존 11 + 12). plan 라이브러리가 child module 경로로 설정을 찾고, 같은 모듈 안 참조만 연결하며, 인스턴스 키가 없는 참조는 모든 인스턴스를 가리킨다고 본다. `local`·모듈 출력·변수를 거친 참조는 따라가지 않는다(값이 알려져 같을 때만 연결). 원본 디렉터리에는 쓰지 않는다 |
| `abt scan account` | 완료 | 33개 항목. 허용 목록 48개 연산(§11-10). v0.2 런타임 검사 11개를 그대로 쓰고 22개를 더했다. 전역 항목은 첫 리전에서 한 번, 리전 항목은 리전마다. CloudTrail 항목(4.1, 4.2, 4.4, 4.5)은 전역이지만 점검하는 모든 리전의 `DescribeTrails`를 ARN으로 합쳐 판정한다. 한 리전에서는 다른 리전의 단일 리전 트레일이 보이지 않기 때문이다(구현 리뷰 v0.3 M-03) |
| 출력·종료 코드 | 완료 | Markdown, 단일 HTML, JSON, SARIF 2.1.0. 0/1/2/3. 상태는 pass·fail·na(판정 대상 없음)·undetermined(IaC, apply 후에야 아는 값 때문에 미정)·error. 정책의 `na`는 두 경우를 묶으므로(§6.2) 보고서에서 대상이 있으면 undetermined로 나눈다. 실행하지 못한 모든 경우(예외 포함)는 2(구현 리뷰 v0.3 M-04, m-07) |
| 설치 | 완료 | wheel에 정책·카탈로그·잠금 파일 포함, 저장소 밖에서는 `~/.cache/abt`. 컨테이너 이미지는 만들지 않았다 |
| 실사용 검증 | 완료(에뮬레이터·공개 데이터) | 공개 모듈 예제 14개, 데모 계정 apply 후 계정 점검(Moto·Floci), 처리량 실측. **실제 계정 검증 없음** |
| Floci 전체, 독립 쌍, E 판정 | 완료 | `v0.3-runtime-pairs-18c6c9873b3d`(커밋 `63cffba`, 49분): Floci Deploy Success 0.98(52/53), Moto 대 Floci 독립 쌍 0.96(163/170), κ 0.91. E_strict 8개(2.8, 2.9, 2.13, 2.16, 3.1.1, 3.2.1, 3.2.2, 3.3.1), E_lenient만 3개(2.14, 3.1.4, 3.2.3; 모두 Floci 편차). 결과는 `releases/v0.3.0/`. 이 실행 전체의 두 번 실행 결정성은 확인하지 않았다 |
| 중단 후 이어 가기 | 완료 | fixture 단위 checkpoint, `--resume`, `--time-cap` |
| 백엔드 A(LocalStack) | **미구현** | 이미지 이용 조건(§4.4-3) 미확인과 문의 미발송 상태가 그대로라 쓰지 않았다 |
| 비교 도구(Prowler 등) | v0.4로 이동 | 소유자 지시로 v0.3 범위가 바뀌었다 |

### v0.4: 비교 도구 확대 (v0.3에서 이동)
- Prowler(B3)를 에뮬레이터 대상으로 실행하는지 확인한다(리전 열거, 서비스별). 네트워크 격리 상태에서 공용 endpoint 호출이 0건인지 검증하고 어댑터를 작성한다.
- Trivy(B2)와 Security Hub v5.0.0 crosswalk(B4) 추가.
- Q_{v,b} 위에서 Prowler Claim Gap, Security Hub와의 주장 비교.
- **DoD**: RQ4 비교표(신뢰구간 포함)가 나온다. 도구별로 "검증 불가" 항목 수가 따로 표시된다.

### v0.4 (계속): 전 섹션 확대와 정답 품질
- Logging·Monitoring·Networking 섹션의 정책과 픽스처, 동치 준수 변형 확충.
- 분류와 Checkov 대응표의 2인 κ 공식 측정.
- **DoD**: 전 항목에 분류가 있고, 가능한 항목에는 정책과 테스트가 있다. κ 수치가 공개된다.

### v0.5: drift와 선언 vs 런타임 (RQ5)
- G3 drift 변이체, Static–Runtime Agreement, Drift Detection Rate.
- **DoD**: H3 검증 결과가 나온다.

### v0.6~v0.9: 안정화
- CloudFormation 입력(cfn-guard 비교) 검토, 다중 리전 확장 실험, 픽스처 묶음 실행 최적화.
- E6 실계정 보정 경로(opt-in) 구현. 비용 상한, 태그 기반 정리, 안전 가드 점검.
- 외부 정책 구현(예: Terratest 변형)의 제출 형식 확정.
- 지표 정의 동결.

### v1.0: 벤치마크 동결과 공개
- 사양 동결: CIS 버전, 픽스처, 백엔드 digest와 소스 빌드 정의, 도구 버전, 지표. 이름은 `aws-baseline-tests-1.0`.
- 기준 결과 공개, 기술 보고서 작성, 편차 카탈로그를 각 에뮬레이터 프로젝트에 공유.
- CITATION.cff, 결과 아카이브(DOI 발급 서비스 검토 ⚠️), 소스 빌드 이미지 보존.
- **DoD**: 외부 사용자가 AWS 계정 없이 문서만 보고 전체 결과를 재현할 수 있다. Docker Hub 과거 태그가 사라져도 소스 빌드 경로로 재현할 수 있다.

## 14. 사실 확인 로그

확인일: 2026-11-29 (최초 작성과 검토 반영 시 재확인). 방법:
- GitHub REST API: `gh api repos/<repo>`의 `license.spdx_id`, `archived`, `pushed_at`, `fork`. `/license`의 LICENSE 원문. `/releases/latest`. `/contents`. 태그 기준 소스 파일.
- Docker Hub API: `/v2/repositories/localstack/localstack/tags`
- 공식 문서·블로그·약관 페이지 직접 열람

| 항목 | 결과 | 상태 |
|---|---|---|
| CIS AWS Foundations 최신 버전(CIS 페이지 표시) | 7.1.0. CIS 월간 업데이트: 7.0.0은 2026-04 게시물, 7.1.0은 2026-11 게시물의 "Updated Last Month" 목록 | ✅ / 정확한 발표일 🔶(월 단위만. 일자는 PDF 표지로 v0.1에서 확인) |
| CIS PDF 라이선스 | 벤치마크 페이지: "freely available in PDF format for non-commercial use". 약관 목차의 "CIS Benchmarks (Free PDF Use) – Creative Commons License" 링크 대상: `creativecommons.org/licenses/by-nc-sa/4.0/legalcode` | ✅ (링크 대상 기준) |
| CIS 과거 버전 제공 방식 | 벤치마크 페이지: "Access a list of archived CIS Benchmarks in Workbench". WorkBench 벤치마크 페이지는 로그인으로 넘어감. `/unsupported-cis-benchmarks`(무로그인 PDF 목록)에는 AWS 없음. 현재 버전은 `learn.cisecurity.org/benchmarks` 등록 양식으로 제공 | ✅ / 7.0.0을 무료 WorkBench 계정으로 받을 수 있는지 ⚠️(계정 생성이 필요해 이번에 하지 않음. v0.1 첫 주) |
| CIS 7.0 항목 수·섹션·비율·빈 Checks | 70개, 섹션 2~6, 34/36, 빈 Checks 4개(2.1.2, 2.1.3, 2.1.4, 6.8) | ✅ Prowler `cis_7.0_aws.json@5.53.0` / CIS PDF 대조 ⚠️(PDF 입수 후 v0.1) |
| Prowler 매핑 파일의 CIS 본문 포함 | `Description`, `RationaleStatement`, `ImpactStatement`, `RemediationProcedure`, `AuditProcedure`, `AdditionalInformation`, `References`, `DefaultValue` | ✅ |
| CIS 7.0 섹션 1의 성격 | Prowler 6.0·7.0 매핑과 Tenable 7.0.0 감사 목록 모두 2.x부터 시작. Security Hub 문서는 5.0.0까지만 대응(5.0에서는 섹션 1이 IAM) | ⚠️ 미확인(공개 1차 출처 없음. PDF 목차로 v0.1에서 확인) |
| CIS 5.0 항목 수·비율 | 63개, 35/28 | ✅ Prowler 메타데이터 |
| CIS 7.1.0의 7.0.0 대비 변경점 | CIS 2026-11 월간 업데이트: Organizations·IAM 확대, 접근·자격 증명 관리 지침 보강, **Bedrock 전용 섹션 신설** | ✅ 요지 / 항목 단위 변경 ⚠️(PDF changelog, v0.1) |
| Security Hub CSPM 지원 CIS 버전 | 5.0.0, 3.0.0, 1.4.0, 1.2.0(6.x·7.x 지원 발표 없음, 보강 때 재확인) | ✅ |
| Security Hub v5.0.0 컨트롤 수·대응 | 40개. CloudWatch.1~14는 manual check. S3.22/S3.23은 v5.0.0 항목 번호 없음 | ✅ |
| Security Hub v5.0.0 지원 발표일 | 2025-10-16 | ✅ (AWS What's New 원문 "Posted on: Oct 16, 2025") |
| LocalStack Community 저장소 | Apache-2.0(LICENSE.txt. API는 NOASSERTION), 아카이브, 마지막 push 2026-03-23, v4.14.0(2026-02-26) | ✅ GitHub API |
| LocalStack 4.14.0의 Moto 의존 | `pyproject.toml@v4.14.0`: `"moto-ext[all]>=5.1.22"` | ✅ |
| LocalStack 4.14.0의 서비스별 Moto 위임 범위 | `services/providers.py@v4.14.0`: S3·KMS·SNS·CloudWatch(v2) native. IAM·STS·EC2·Logs·S3 Control 혼합 또는 대부분 Moto. Config 전부 Moto. CloudTrail·Security Hub·Access Analyzer·RDS·EFS·Organizations·Account provider 없음. 잠금 파일 `moto-ext==5.1.24` | ✅ 서비스 단위 / 연산 단위 ⚠️(v0.1에서 `specs/lineage/`로 세분) |
| LocalStack auth token 필요 시점 | 2026-03-23부터 단일 이미지에 토큰 필요(블로그). changelog상 해당 릴리스는 "v2026.03, March 23, 2026". Docker Hub 태그 `2026.03.0` 존재 | ✅ (날짜 기준. 2026.03 릴리스 노트도 토큰 요구를 명시) |
| LocalStack 무료 플랜·OSS 제도 | Hobby(비상업), Student, OSS 프로젝트 후원(승인 필요) | ✅ (공식 라이선스 문서) |
| LocalStack 이용약관 | 2026-03-23 시행. Emulator 정의에 컨테이너 이미지 포함. 수정·배포 금지. 무료 이용은 비상업. 미러링만 예외 | ✅ |
| 약관이 과거 Apache-2.0 Community 이미지에 적용되는지 | 2026-11-29 재확인: 약관에 Apache-2.0·Community·과거 버전 언급 없음. 블로그는 과거 태그 무인증 실행과 소스 공개 유지만 밝힘 | ⚖️ (문서로는 더 확인 불가. v0.2 착수 시 서면 문의) |
| 과거 Community 태그의 무인증 실행 | 가능(2025-12 블로그 FAQ). 제공 기한 언급 없음 | ✅ |
| LocalStack `4.14.0` 이미지 digest | `sha256:3ebc37595918b8accb852f8048fef2aff047d465167edd655528065b07bc364a` | ✅ (Docker Hub API) |
| LocalStack v4.14.0 소스 빌드 재현성 | 베이스 이미지 digest 고정. 요구 파일은 `==` 고정, 해시 없음. 빌드 중 고정되지 않은 내려받기(apt, Node `latest-v22.x`, `npm@latest`, `pip --upgrade --pre localstack`, `lpm install`) | ✅ 원본 그대로는 비트 단위 재현 불가 / 고정한 수정 Dockerfile의 기능 동등성 ⚠️(v0.2 빌드) |
| LocalStack 현행 최신 태그 | 2026.11.1(2026-11-27) | ✅ |
| terraform-local | Apache-2.0, 아카이브 | ✅ |
| Moto | Apache-2.0, 5.2.6, server mode 문서, IMPLEMENTATION_COVERAGE.md | ✅ |
| Moto server 내부 API | `/moto-api/reset`, `/moto-api/reset-auth`, `/moto-api/seed` 등. 시계 조작 endpoint 없음 | ✅ (`moto_api/_internal/urls.py@5.2.6`) |
| LocalStack 4.14.0·Floci의 시간 조작 지원 | LocalStack: 시간 라이브러리·설정·내부 endpoint 없음, init hook 경로만 이론상 가능(시험 안 함). Floci: `ClockProducer`가 `Clock.systemUTC()`, 설정 키 없음 | ✅ 지원 수단 없음(문서화되지 않은 경로는 단정 안 함) |
| Moto·LocalStack CE·Floci의 항목별 API 지원 | 서비스 단위 존재 여부는 §7.3 표로 확인 | 🔶 (연산·속성 단위는 v0.2 AttributeSupport 측정 대상) |
| Floci | MIT, 2.5.0, 2026-02 생성, 주 언어 Java, Moto·LocalStack 의존 없음, README "No account. No auth token.". 서비스 범위는 §7.3 표(CloudTrail·Config·KMS·EC2 등 있음, S3 MFA Delete 없음, Security Hub·Access Analyzer 부분) | ✅ 문서·핸들러 / 동작 충실도 ⚠️(v0.2 측정) |
| LocalEmu | Apache-2.0(LICENSE 원문, Atlassian 저작권 표기. API는 NOASSERTION), v1.4.0(2026-11-06), `fork: false` | ✅ |
| OPA / Conftest | Apache-2.0, v1.23.0 / v0.71.1 (Conftest API는 NOASSERTION) | ✅ |
| OPA v1 문법 필수화 | v1.0.0(2024-12-20) 릴리스 노트: `if`·`contains` 필수 | ✅ |
| OpenTofu | MPL-2.0, v1.13.10 | ✅ |
| Terraform | BUSL-1.1(1.6.0 이후, LICENSE 원문. API는 NOASSERTION), v1.17.2. Additional Use Grant 원문 | ✅ |
| AWS provider | MPL-2.0, v6.74.0 | ✅ |
| provider v6.74.0과 LocalStack CE 4.14.0의 호환성 | 공개된 호환성 진술·이슈 없음. LocalStack 문서는 "terraform-provider-aws version 5.x and later"만 표기 | ⚠️ (문서로 확인 불가. v0.2 첫 apply에서 확인) |
| Terratest | Apache-2.0, `modules/core/v2.0.0` | ✅ / 모듈 구조 변경 ⚠️ |
| Checkov | Apache-2.0, 3.4.11 | ✅ |
| Checkov의 CIS AWS 매핑 | 3.4.11 소스에 CIS AWS 매핑 없음("CIS" 일치는 Kubernetes 주석뿐, `benchmarks` 기본값 `{}`). `benchmarks`는 API 키가 설정된 경우에만 고객 run config에서 채움. 키 없는 공개 경로는 `guideline`·`id`만 | ✅ |
| Prowler | Apache-2.0, 5.53.0, CIS 1.4/1.5/2.0/3.0/4.0/5.0/6.0/7.0 매핑 파일. 7.1 매핑은 5.53.0과 master(2026-11-27)에 없음 | ✅ |
| Prowler의 사용자 지정 endpoint | STS에는 명시 전달. 다른 클라이언트와 `describe_regions`는 `endpoint_url`을 지정하지 않아 botocore 전역 변수(1.31.0부터, Prowler는 1.40.61)를 따름. 후보 리전은 내장 JSON ∩ `describe_regions` | ✅ 코드 판독 / 실제 실행 🔶(v0.3) |
| Trivy, cfn-guard, Cloud Custodian, Steampipe AWS compliance mod | Apache-2.0 | ✅ |
| ScoutSuite | GPL-2.0, 마지막 릴리스 2024-05 | ✅ |
| Terrascan | 아카이브 | ✅ |
| AWS Config CIS 적합성 팩 | 문서 샘플 목록은 v1.4 Level 1·2만. awslabs 저장소에 v1.3과 버전 없는 파일 | ✅ (최신 CIS 대응 팩 없음) |
| 학술 선행 연구 | 15편 서지 확인(DOI는 Crossref, arXiv는 초록 페이지). 공백 5개 정리(§4.3) | ✅ 서지 / 본문 정독·dblp 보강 🔶(v0.1) |
| CIS 항목 번호·자체 요약의 MIT 배포 허용 범위 | — | ⚖️ |
| Prowler 매핑 파일 속 CIS 본문의 권리 | — | ⚖️ |
| Prowler 실행 결과에 CIS 문구 필드가 실리는지 | CIS compliance CSV 모델(`AWSCISModel`)에 RationaleStatement·RemediationProcedure·AuditProcedure 등 포함. CIS AWS는 OCSF compliance 출력 설정이 없음 | ✅ CSV / OCSF 경로 없음은 🔶 |
| BUSL Terraform의 연구용 로컬 사용 | 일반적 해석상 허용 | ⚖️ |
| 검정력 추정치(Wilson 반폭 0.134~0.169) | n=30/40/50, p=0.5, z=1.96으로 재계산: 0.169/0.148/0.134 | ✅ 계산 / 입력 \|Q_v\| 규모 ⚠️(G0 분류와 픽스처 수가 정해지는 v0.1에서 재계산) |
| 실행 시간 추정(9~18시간) | 가정에 따른 계산 | ⚠️ (v0.2 실측) |
| E6 1회 비용 추정(약 USD 5.04) | us-east-1 공식 요금 페이지·Price List API(게시 2026-11-25) 단가 × 가정 수량(§7.5) | ✅ 단가 / 금액은 추정(E6 첫 실행 실측으로 갱신) |
| KMS 삭제 예약 키 요금 | KMS 요금 페이지: 삭제 예약된 고객 관리형 키는 무료 | ✅ (이전 초안의 "삭제 대기 중 비용 발생" 서술 정정) |
| LLM 보조 작성 비용 추정(Opus 5.5 $148.18, Sonnet 5.5 $74.09, Haiku 5.5 $3.70) | Anthropic 공식 요금 문서 단가 × 가정 토큰·호출 수(§3.4) | ✅ 단가 / 금액은 추정(v0.1 사용량 실측으로 갱신). `claude.com/pricing` 대조 🔶 |

## 15. 열린 질문과 결정 사항

**결정 사항(이번 개정)**

- 시간 의존 항목: server mode 백엔드에서 시간 경과를 재현하지 않는다. Moto in-process로만 가능하면 `E-inproc`로, 아무 백엔드도 안 되면 `R`로 분류한다. RAC는 포함/제외 두 값을 보고한다(§5.1, §6.1, §9.2).
- E 판정: 엄격 기준은 서로 다른 구현 계보 2개 이상, 완화 기준은 백엔드 1개 이상이다(§7.3).
- Claim Gap: 실행한 도구(Prowler)에만, 검증 가능 집합 Q_{v,b} 위에서 계산한다. Security Hub는 주장 비교만, Checkov는 정확도만 비교한다(§6.2).
- LICENSE 저작권자 표기: `Copyright (c) 2026 CH015`를 유지한다. "CH015"는 프로젝트 소유자의 공개 GitHub 핸들(`ch015`)이며, 소유자가 2026-11-29에 확인했다(설계 검토 R-25). 커밋 메타데이터에는 이메일 주소를 넣지 않는다(작성자 이름 `ch015`, 이메일 빈 값).

**열린 질문**

1. CIS 대상 버전: v7.0.0을 쓸지 v7.1.0을 쓸지. §4.1 결정 규칙으로 v0.1 첫 작업에서 정한다.
2. 현행 LocalStack(토큰 필요)을 결과표에 넣을지. 넣는다면 "참고 열"로만 둔다. OSS 후원 라이선스를 신청할지도 정해야 한다.
3. LocalStack이 과거 이미지 이용 조건에 대해 서면 확인을 주지 않으면, Docker Hub 이미지를 기본 경로에서 빼고 소스 빌드만 쓸지 정해야 한다.
4. Floci가 v0.2 평가에서 부적합하면 독립 계보 백엔드를 어떻게 확보할지. CloudTrail·Config·IAM·EC2 항목의 E_strict가 Floci에 달려 있어(§7.3 서비스별 표) 영향이 크다. **v0.2 상태**: v0.2 항목(IAM, S3, RDS, EFS, EC2)에서는 사용 가능으로 판정했다(§13 "v0.2 구현 현황"). CloudTrail·Config는 미확인이다.
5. 실계정 보정(E6)을 v1.0 범위에 넣을지. 비용과 안전 부담이 있다.
6. 외부 픽스처 기여자와 독립 분류자(순환성 완화, κ)를 확보할 수 있는지.

## 16. 변경 이력

| 날짜 | 버전 | 내용 |
|---|---|---|
| 2026-11-29 | v0 | 최초 초안 |
| 2026-11-29 | v0.1 | 독립 검토 반영. blocker 2건, major 9건 해결. minor는 R-25(3) 저작권자 표기를 제외하고 반영. 세부 내용은 별도 보관한 검토 대응 기록 |
| 2026-11-29 | v0.1.1 | 보강. 저작권자 표기를 소유자 확인으로 확정(§15). CIS·AWS 문서 사실 재확인(§4.1). 서비스별 구현 계보 표와 시간 조작·소스 빌드·도구 동작 확인(§4.2, §7.3, §9). 선행 연구 1차 조사(§4.3). E6와 LLM 보조 비용 추정(§7.5, §3.4). 남은 미확인 항목에 다음 확인 시점 기록(§14) |
| 2026-11-29 | v0.1 구현 | 정적 검사 v0.1 구현. 설계와 달라진 점(plan JSON 커밋, `opa eval` 직접 사용, 손으로 쓴 변이체, plan diff 기반 영향 항목 계산, 판정 레코드 필드)과 미구현 항목을 §13 "v0.1 구현 현황"에 기록 |
| 2026-11-29 | v0.1 구현 검토 반영 | 구현 검토(blocker 1, major 8, minor 11) 반영. run_id 입력 확대, 도구별 Q_v와 공통 비교표, 빠진 지표 구현, 생략 속성의 AWS 기본값 판정, 2.14 정책 연결 경로 전체, 작성 순서 통제 수준 정정(§5.5, §12), AI 사용 기록을 `docs/ai-use.md`로 이전(§3.4) |
| 2026-11-30 | v0.2 구현 | 에뮬레이터 런타임 구현(백엔드 B Moto 두 형태, C Floci). 런타임 안전장치와 개발 중 사고 기록(§11-7), Moto·Floci digest(§9.1), 수동 CI job(§9.4), §13 "v0.2 구현 현황". 백엔드 A와 소스 빌드, E_strict 판정은 미구현 |
| 2026-11-30 | v0.2 구현 검토 반영 | 구현 검토(major 4, minor 12) 반영. 런타임 3.1.1 주체 조건, Q_{v,b}와 배포 조건부 정확도(§6.2), 응답 기반 Attribute Support, fixture 단위 실패 기록과 미완 실행(§13), 컨테이너 소켓 표본(§11-7), 플랫폼 digest를 run_id에, 수동 CI 두 번 실행 비교(§9.4). 대표 수치를 HEAD 실행으로 교체하고 결과 파일을 `releases/v0.2.0/`에 보존(§13) |
| 2026-12-03 | v0.3 구현 | 소유자 지시로 v0.3을 실사용 경로로 바꾸고 비교 도구는 v0.4로 이동(§13). `abt scan iac`·`abt scan account`(§8.1a), 읽기 전용 허용 목록과 디렉터리 plan 안전장치(§11-10), §3.2 범위 조정, CI `install-and-scan`과 수동 `verify.yml`(§9.4), E_strict/E_lenient 판정과 이어 가기, Floci 전체·독립 쌍 결과(`releases/v0.3.0/`) |
| 2026-12-03 | v0.3 구현 검토 반영 | 구현 검토(major 4, minor 8) 반영. 디렉터리 점검이 코드를 실행한다는 점을 문서에 맞추고 plan 전 검사(`data "external"`, 저장소 모듈 출처, provider 짧은 목록)와 `--trust-code`를 넣음(§11-10). 상태 `undetermined`와 종료 코드 규약 복구, apply 후에만 아는 CIDR의 미정 처리, NACL 규칙 순서, CloudTrail 다중 리전, KMS·버킷 단위 오류, `*.tf.json`, SARIF 경로, `abt cache`, `constraints.txt`(§13 v0.3 표) |
