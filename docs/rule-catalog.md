# 규칙 카탈로그 (자동 생성)

총 123개 규칙. OCL 규칙은 UDDL 1.1 Ch.8의 `inv` 103개와 1:1로 대응합니다 (구현: `src/facemodeler/rules/ocl.py`). 구조(MM) 규칙은 Ch.7 EMOF 적합성, G 규칙은 FACE RIG Vol.3 가이드, Q 규칙은 Ch.6 Query 문법·제약입니다.

SDM 3.1.10 전체(2,530개 요소)에 모든 규칙을 적용한 자기 검증 결과: 위반 0건 (`tests/test_rules.py`).

## 구조 (메타모델 적합성) — 8개

| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |
|---|---|---|---|---|---|---|
| MM01 | * | MM.unresolvedReference | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | 참조 대상이 존재하지 않습니다 |  |
| MM02 | * | MM.referenceType | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | 참조 대상의 type이 메타모델과 맞지 않습니다 |  |
| MM03 | * | MM.requiredFeature | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | 필수 attribute/reference/containment가 비어 있습니다 (multiplicity 하한 위반) |  |
| MM04 | * | MM.upperMultiplicity | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | multiplicity 상한을 초과했습니다 |  |
| MM05 | * | MM.primitiveValue | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | attribute 값의 형식이 잘못되었습니다 |  |
| MM06 | * | MM.unsupportedContent | warning | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | 해석하지 못한 하위 XML이 그대로 보존되어 있습니다 |  |
| MM07 | * | MM.duplicateId | error | UDDL 1.1 Ch.4 #2 | xmi:id가 중복됩니다 |  |
| MM08 | * | MM.containerLevel | error | UDDL 1.1 Ch.4 #1, Ch.7 (EMOF) | 요소가 잘못된 package에 들어 있습니다 |  |

## OCL 불변식 (UDDL 1.1 Ch.8) — 103개

| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |
|---|---|---|---|---|---|---|
| DM01 | datamodel.Element | nameIsValidIdentifier | error | UDDL 1.1 §8.2 | name은 영문자로 시작하는 영문/숫자/_ identifier여야 합니다 ([a-zA-Z][_a-zA-Z0-9]*) |  |
| DM02 | datamodel.Element | nonEmptyDescription | error | UDDL 1.1 §8.2 | 이 metaclass의 요소는 description이 비어 있으면 안 됩니다 |  |
| DM03 | datamodel.DataModel | hasUniqueName | error | UDDL 1.1 §8.2 | DataModel 직속 CDM/LDM/PDM name은 서로 달라야 합니다(대소문자 무시) |  |
| C01 | conceptual.Element | hasUniqueName | error | UDDL 1.1 §8.3 | Conceptual Element name은 전체에서 유일해야 합니다(대소문자 무시) |  |
| L01 | logical.Element | hasUniqueName | error | UDDL 1.1 §8.4 | Logical Element name은 전체에서 유일해야 합니다(Constraint 제외) |  |
| P01 | platform.Element | hasUniqueName | error | UDDL 1.1 §8.5 | Platform Element name은 전체에서 유일해야 합니다 |  |
| C02 | conceptual.Entity | characteristicsHaveUniqueRolenames | error | UDDL 1.1 §8.3 | Entity 안에서 Characteristic rolename은 유일해야 합니다 |  |
| L02 | logical.Entity | characteristicsHaveUniqueRolenames | error | UDDL 1.1 §8.4 | Entity 안에서 Characteristic rolename은 유일해야 합니다 |  |
| P02 | platform.Entity | characteristicsHaveUniqueRolenames | error | UDDL 1.1 §8.5 | Entity 안에서 Characteristic rolename은 유일해야 합니다 |  |
| C03 | conceptual.Entity | specializingCharacteristicsConsistent | error | UDDL 1.1 §8.3 | Characteristic은 specialize 대상 Entity의 Characteristic만 specialize할 수 있습니다 |  |
| C04 | conceptual.Entity | noCyclesInSpecialization | error | UDDL 1.1 §8.3 | Entity specialization에 순환이 있으면 안 됩니다 |  |
| C05 | conceptual.Entity | hasAtLeastOneLocalCharacteristic | error | UDDL 1.1 §8.3 | Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다 |  |
| L06 | logical.Entity | hasAtLeastOneLocalCharacteristic | error | UDDL 1.1 §8.4 | Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다(generalization hierarchy 중간은 예외) |  |
| P06 | platform.Entity | hasAtLeastOneLocalCharacteristic | error | UDDL 1.1 §8.5 | Entity는 직접 정의한 Characteristic이 1개 이상 있어야 합니다(generalization hierarchy에 속하면 예외) |  |
| C06 | conceptual.Association | hasAtLeastTwoParticipants | error | UDDL 1.1 §8.3 | Association에는 Participant가 2개 이상 있어야 합니다 |  |
| L03 | logical.Entity | compositionsConsistentWithRealization | error | UDDL 1.1 §8.4 | Logical Composition은 realize 대상 Conceptual Entity의 Composition을 realize해야 합니다 |  |
| P03 | platform.Entity | compositionsConsistentWithRealization | error | UDDL 1.1 §8.5 | Platform Composition은 realize 대상 Logical Entity의 Composition을 realize해야 합니다 |  |
| L04 | logical.Entity | realizedCompositionsHaveDifferentTypes | error | UDDL 1.1 §8.4 | 같은 Conceptual Composition을 realize하는 Composition들은 서로 다른 Measurement이고 multiplicity가 같아야 합니다 |  |
| P04 | platform.Entity | realizedCompositionsHaveDifferentTypes | error | UDDL 1.1 §8.5 | 같은 Logical Composition을 realize하는 Composition들은 서로 다른 PlatformDataType이고 multiplicity가 같아야 합니다 |  |
| L05 | logical.Entity | specializationConsistentWithRealization | error | UDDL 1.1 §8.4 | Entity specialization은 realize 대상의 specialization과 일치해야 합니다 |  |
| P05 | platform.Entity | specializationConsistentWithRealization | error | UDDL 1.1 §8.5 | Entity specialization은 realize 대상의 specialization과 일치해야 합니다 |  |
| L07 | logical.Association | participantsConsistentWithRealization | error | UDDL 1.1 §8.4 | Logical Participant는 realize 대상 Conceptual Association의 Participant를 realize해야 합니다 |  |
| L08 | logical.Association | participantsRealizeUniquely | error | UDDL 1.1 §8.4 | Participant들은 서로 다른 Participant를 realize해야 합니다 |  |
| P07 | platform.Association | participantsConsistentWithRealization | error | UDDL 1.1 §8.5 | Platform Participant는 realize 대상 Logical Association의 Participant를 realize해야 합니다 |  |
| P08 | platform.Association | participantsRealizeUniquely | error | UDDL 1.1 §8.5 | Participant들은 서로 다른 Participant를 realize해야 합니다 |  |
| C07 | conceptual.Characteristic | rolenameIsValidIdentifier | error | UDDL 1.1 §8.3 | rolename은 valid identifier여야 합니다 |  |
| C08 | conceptual.Characteristic | lowerBound_LTE_UpperBound | error | UDDL 1.1 §8.3 | lowerBound ≤ upperBound 이어야 합니다(upperBound=-1 제외) |  |
| C09 | conceptual.Characteristic | upperBoundValid | error | UDDL 1.1 §8.3 | upperBound는 -1 또는 1 이상이어야 합니다 |  |
| L09 | logical.Characteristic | rolenameIsValidIdentifier | error | UDDL 1.1 §8.4 | rolename은 valid identifier여야 합니다 |  |
| L10 | logical.Characteristic | lowerBound_LTE_UpperBound | error | UDDL 1.1 §8.4 | lowerBound ≤ upperBound 이어야 합니다(upperBound=-1 제외) |  |
| L11 | logical.Characteristic | upperBoundValid | error | UDDL 1.1 §8.4 | upperBound는 -1 또는 1 이상이어야 합니다 |  |
| P09 | platform.Characteristic | rolenameIsValidIdentifier | error | UDDL 1.1 §8.5 | rolename은 valid identifier여야 합니다 |  |
| P10 | platform.Characteristic | lowerBound_LTE_UpperBound | error | UDDL 1.1 §8.5 | lowerBound ≤ upperBound 이어야 합니다(upperBound=-1 제외) |  |
| P11 | platform.Characteristic | upperBoundValid | error | UDDL 1.1 §8.5 | upperBound는 -1 또는 1 이상이어야 합니다 |  |
| C10 | conceptual.Characteristic | lowerBoundValid | error | UDDL 1.1 §8.3 | lowerBound는 0 이상이어야 합니다 |  |
| C11 | conceptual.Characteristic | specializeCharacteristicOnce | error | UDDL 1.1 §8.3 | 하나의 Characteristic은 generalization hierarchy 안에서 한 번만 specialize될 수 있습니다 |  |
| L12 | logical.Characteristic | specializationConsistentWithRealization | error | UDDL 1.1 §8.4 | Characteristic specialization은 realize 대상의 specialization과 일치해야 합니다 |  |
| P12 | platform.Characteristic | specializationConsistentWithRealization | error | UDDL 1.1 §8.5 | Characteristic specialization은 realize 대상의 specialization과 일치해야 합니다 |  |
| C12 | conceptual.Composition | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.3 | specialize한 Composition의 multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| C13 | conceptual.Composition | typeConsistentWithSpecialization | error | UDDL 1.1 §8.3 | Composition은 Composition만 specialize할 수 있고, type은 같거나 그 specialization이어야 합니다 |  |
| C14 | conceptual.Composition | specializationDistinct | error | UDDL 1.1 §8.3 | specialize한 Composition은 type 또는 multiplicity가 specialize 대상과 달라야 합니다 |  |
| L13 | logical.Composition | typeConsistentWithRealization | error | UDDL 1.1 §8.4 | Composition type은 realize 대상 Composition type(Observable/Entity)을 realize해야 합니다 |  |
| P13 | platform.Composition | typeConsistentWithRealization | error | UDDL 1.1 §8.5 | Composition type은 realize 대상 Composition type(Measurement/Entity)을 realize해야 합니다 |  |
| L14 | logical.Composition | multiplicityConsistentWithRealization | error | UDDL 1.1 §8.4 | multiplicity는 realize 대상보다 같거나 더 제한적이어야 합니다 |  |
| P14 | platform.Composition | multiplicityConsistentWithRealization | error | UDDL 1.1 §8.5 | multiplicity는 realize 대상보다 같거나 더 제한적이어야 합니다 |  |
| L15 | logical.Composition | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.4 | multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| P15 | platform.Composition | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.5 | multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| P16 | platform.Composition | composedNumberHasPrecisionSet | error | UDDL 1.1 §8.5 | Number type Composition은 precision > 0 이어야 합니다 |  |
| C15 | conceptual.Participant | rolenameDefined | error | UDDL 1.1 §8.3 | Participant는 rolename이 있어야 합니다(직접 지정 또는 path 투영) |  |
| L16 | logical.Participant | rolenameDefined | error | UDDL 1.1 §8.4 | Participant는 rolename이 있어야 합니다(직접 지정 또는 path 투영) |  |
| P17 | platform.Participant | rolenameDefined | error | UDDL 1.1 §8.5 | Participant는 rolename이 있어야 합니다(직접 지정 또는 path 투영) |  |
| C16 | conceptual.Participant | pathNodeResolvable | error | UDDL 1.1 §8.3 | path의 첫 PathNode는 Participant type에서 도달 가능해야 합니다 |  |
| C17 | conceptual.Participant | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.3 | Participant multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| L19 | logical.Participant | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.4 | Participant multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| P20 | platform.Participant | multiplicityConsistentWithSpecialization | error | UDDL 1.1 §8.5 | Participant multiplicity는 specialize 대상보다 같거나 더 제한적이어야 합니다 |  |
| C18 | conceptual.Participant | typeConsistentWithSpecialization | error | UDDL 1.1 §8.3 | Participant specialization: type과 path가 specialize 대상과 같거나 그 specialization이어야 합니다 |  |
| C19 | conceptual.Participant | specializationDistinct | error | UDDL 1.1 §8.3 | specialize한 Participant는 type/path/multiplicity 중 하나가 specialize 대상과 달라야 합니다 |  |
| L17 | logical.Participant | typeConsistentWithRealization | error | UDDL 1.1 §8.4 | Participant type과 path는 realize 대상의 type과 path를 realize해야 합니다 |  |
| L18 | logical.Participant | multiplicityConsistentWithRealization | error | UDDL 1.1 §8.4 | Participant multiplicity(source 포함)는 realize 대상보다 같거나 더 제한적이어야 합니다 |  |
| P18 | platform.Participant | typeConsistentWithRealization | error | UDDL 1.1 §8.5 | Participant type과 path는 realize 대상의 type과 path를 realize해야 합니다 |  |
| P19 | platform.Participant | multiplicityConsistentWithRealization | error | UDDL 1.1 §8.5 | Participant multiplicity(source 포함)는 realize 대상보다 같거나 더 제한적이어야 합니다 |  |
| C24 | conceptual.PathNode | pathNodeResolvable | error | UDDL 1.1 §8.3 | path의 다음 PathNode는 이전 PathNode type에서 도달 가능해야 합니다 |  |
| C20 | conceptual.CompositeQuery | compositionsHaveUniqueRolenames | error | UDDL 1.1 §8.3 | QueryComposition rolename은 CompositeQuery 안에서 유일해야 합니다 |  |
| C21 | conceptual.CompositeQuery | noCyclesInConstruction | error | UDDL 1.1 §8.3 | CompositeQuery는 자기 자신을 (간접적으로도) 합성할 수 없습니다 |  |
| C22 | conceptual.CompositeQuery | viewComposedOnce | error | UDDL 1.1 §8.3 | 같은 View를 두 번 합성할 수 없습니다 |  |
| L20 | logical.CompositeQuery | compositionsHaveUniqueRolenames | error | UDDL 1.1 §8.4 | QueryComposition rolename은 CompositeQuery 안에서 유일해야 합니다 |  |
| L21 | logical.CompositeQuery | noCyclesInConstruction | error | UDDL 1.1 §8.4 | CompositeQuery는 자기 자신을 (간접적으로도) 합성할 수 없습니다 |  |
| L22 | logical.CompositeQuery | viewComposedOnce | error | UDDL 1.1 §8.4 | 같은 View를 두 번 합성할 수 없습니다 |  |
| L23 | logical.CompositeQuery | compositionsConsistentWithRealization | error | UDDL 1.1 §8.4 | QueryComposition은 realize 대상 CompositeQuery의 QueryComposition을 realize해야 합니다 |  |
| L24 | logical.CompositeQuery | realizationUnionConsistent | error | UDDL 1.1 §8.4 | isUnion 값이 realize 대상과 같아야 합니다 |  |
| L25 | logical.CompositeQuery | realizedCompositionsHaveDifferentTypes | error | UDDL 1.1 §8.4 | 두 QueryComposition이 같은 QueryComposition을 realize할 수 없습니다 |  |
| P21 | platform.CompositeQuery | compositionsHaveUniqueRolenames | error | UDDL 1.1 §8.5 | QueryComposition rolename은 CompositeQuery 안에서 유일해야 합니다 |  |
| P22 | platform.CompositeQuery | noCyclesInConstruction | error | UDDL 1.1 §8.5 | CompositeQuery는 자기 자신을 (간접적으로도) 합성할 수 없습니다 |  |
| P23 | platform.CompositeQuery | viewComposedOnce | error | UDDL 1.1 §8.5 | 같은 View를 두 번 합성할 수 없습니다 |  |
| P24 | platform.CompositeQuery | compositionsConsistentWithRealization | error | UDDL 1.1 §8.5 | QueryComposition은 realize 대상 CompositeQuery의 QueryComposition을 realize해야 합니다 |  |
| P25 | platform.CompositeQuery | realizationUnionConsistent | error | UDDL 1.1 §8.5 | isUnion 값이 realize 대상과 같아야 합니다 |  |
| P26 | platform.CompositeQuery | realizedCompositionsHaveDifferentTypes | error | UDDL 1.1 §8.5 | 두 QueryComposition이 같은 QueryComposition을 realize할 수 없습니다 |  |
| C23 | conceptual.QueryComposition | rolenameIsValidIdentifier | error | UDDL 1.1 §8.3 | QueryComposition rolename은 valid identifier여야 합니다 |  |
| L26 | logical.QueryComposition | rolenameIsValidIdentifier | error | UDDL 1.1 §8.4 | QueryComposition rolename은 valid identifier여야 합니다 |  |
| L27 | logical.QueryComposition | typeConsistentWithRealization | error | UDDL 1.1 §8.4 | QueryComposition type은 realize 대상의 type을 realize해야 합니다 |  |
| P27 | platform.QueryComposition | rolenameIsValidIdentifier | error | UDDL 1.1 §8.5 | QueryComposition rolename은 valid identifier여야 합니다 |  |
| P28 | platform.QueryComposition | typeConsistentWithRealization | error | UDDL 1.1 §8.5 | QueryComposition type은 realize 대상의 type을 realize해야 합니다 |  |
| L28 | logical.ValueTypeUnit | appropriateLabelsForEnumeratedConstraint | error | UDDL 1.1 §8.4 | EnumerationConstraint가 있으면 valueType은 Enumerated이고 allowedValue은 그 label이어야 합니다 |  |
| L29 | logical.ValueType | nameOfValueTypeMatchesNameOfMetaclass | error | UDDL 1.1 §8.4 | ValueType name은 메타클래스 name과 같아야 합니다(Enumerated 제외) |  |
| L30 | logical.FixedLengthStringConstraint | nonNegativeLength | error | UDDL 1.1 §8.4 | FixedLengthStringConstraint의 length는 0보다 커야 합니다 |  |
| L31 | logical.Enumerated | enumerationLabelNameUnique | error | UDDL 1.1 §8.4 | EnumerationLabel name은 Enumerated 안에서 유일해야 합니다 |  |
| L32 | logical.MeasurementSystem | onlyOneEnumeratedMeasurementSystem | error | UDDL 1.1 §8.4 | Enumerated ValueType axis를 쓰는 MeasurementSystem은 'AbstractDiscreteSetMeasurementSystem' 하나뿐이어야 합니다 |  |
| L33 | logical.MeasurementSystem | measurementSystemConsistentWithCoordinateSystem | error | UDDL 1.1 §8.4 | MeasurementSystem axis들은 CoordinateSystem axis와 1:1로 대응해야 합니다 |  |
| L34 | logical.MeasurementSystem | referencePointPartsConsistentWithAxes | error | UDDL 1.1 §8.4 | ReferencePointPart의 axis는 이 MeasurementSystem의 axis가어야 합니다 |  |
| L35 | logical.MeasurementSystem | referencePointPartsCoverAllAxes | error | UDDL 1.1 §8.4 | 각 ReferencePoint의 part VTU 집합은 axis의 기본 VTU 집합과 같아야 합니다 |  |
| L36 | logical.MeasurementSystem | hasSufficientReferencePoints | error | UDDL 1.1 §8.4 | ReferencePoint가 있다면 axis 개수 이상이어야 합니다 |  |
| L37 | logical.ReferencePoint | noAmbiguousVTUReference | error | UDDL 1.1 §8.4 | 같은 VTU를 쓰는 ReferencePointPart들은 서로 다른(비어 있지 않은) axis를 가져야 합니다 |  |
| L38 | logical.Measurement | enumeratedMeasurementUsesEnumeratedMeasurementSystem | error | UDDL 1.1 §8.4 | Enumerated Measurement는 'AbstractDiscreteSetMeasurementSystem'를 써야 하고, 그 외는 쓰면 안 됩니다 |  |
| L39 | logical.Measurement | measurementConsistentWithMeasurementSystem | error | UDDL 1.1 §8.4 | Measurement axis는 MeasurementSystem axis와 1:1 대응해야 합니다(Standard MS면 axis 없음) |  |
| L40 | logical.Measurement | noCyclesInMeasurements | error | UDDL 1.1 §8.4 | Measurement는 자기 자신을 MeasurementAttribute로 (간접적으로도) 사용할 수 없습니다 |  |
| L41 | logical.Measurement | measurementAttributesHaveUniqueRolenames | error | UDDL 1.1 §8.4 | MeasurementAttribute rolename은 유일해야 합니다 |  |
| P29 | platform.PlatformDataType | vtuRealizedByPrimitive | error | UDDL 1.1 §8.5 | ValueTypeUnit은 Primitive로만 realize할 수 있습니다 |  |
| P30 | platform.PlatformDataType | collectionRealizesStandardMeasurement | error | UDDL 1.1 §8.5 | Array/Sequence는 StandardMeasurementSystem 기반 Measurement만 realize할 수 있습니다 |  |
| P31 | platform.PlatformDataType | platformDataTypeConsistentlyRealizesMeasurementAxis | error | UDDL 1.1 §8.5 | MeasurementAxis: VTU 1개면 Primitive, 여러 개면 VTU당 member 1개인 Struct로 realize해야 합니다 |  |
| P32 | platform.PlatformDataType | platformDataTypeConsistentlyRealizesMeasurement | error | UDDL 1.1 §8.5 | Measurement 구조(axis·VTU·attribute)에 맞는 Primitive/Struct로 realize해야 합니다 (Vol3 Table 4) |  |
| P33 | platform.Struct | structMembersConsistentlyRealizeMeasurementAttributes | error | UDDL 1.1 §8.5 | MeasurementAttribute마다 StructMember 1개가 realize해야 합니다 |  |
| P34 | platform.StructMember | typeConsistentWithRealization | error | UDDL 1.1 §8.5 | MeasurementAttribute를 realize하는 member의 type은 그 attribute type을 realize해야 합니다 |  |
| P35 | platform.StructMember | composedNumberHasPrecisionSet | error | UDDL 1.1 §8.5 | Number type StructMember는 precision > 0 이어야 합니다 |  |

## Query (Ch.6) — 3개

| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |
|---|---|---|---|---|---|---|
| Q01 | conceptual.Query | Q.querySpecification | error | UDDL 1.1 §6.1 (EBNF), §6.2 | Query specification이 문법 또는 제약에 맞지 않습니다 |  |
| Q02 | logical.Query | Q.querySpecificationLogical | error | UDDL 1.1 §6.1 (EBNF), §6.2 | Query specification이 문법 또는 제약에 맞지 않습니다 |  |
| Q03 | platform.Query | Q.querySpecificationPlatform | error | UDDL 1.1 §6.1 (EBNF), §6.2 | Query specification이 문법 또는 제약에 맞지 않습니다 |  |

## 가이드 (FACE RIG Vol.3) — 8개

| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |
|---|---|---|---|---|---|---|
| G01 | conceptual.Entity | G.singleObservable | warning | FACE RIG Vol.3 §5.6 (Single Observable) | 한 Entity 정의 안에서 같은 Observable은 한 번만 사용해야 합니다 | rule.singleObservable |
| G02 | conceptual.Entity | G.entityUniqueness | warning | FACE RIG Vol.3 §3.2.2.2.1.3, §5.6; UDDL §8.3 getEntityIdentity | Conceptual Entity는 Characteristic·specializes·basisEntity 조합이 다른 Entity와 달라야 합니다 (Entity Uniqueness) | rule.entityUniqueness |
| G03 | conceptual.Entity | G.identifierRequired | warning | FACE RIG Vol.3 Glossary 'Association' | Conceptual Entity/Association의 Composition에 Identifier Observable이 포함되어야 합니다(가이드) | rule.identifierRequired |
| G04 | logical.Entity | G.singleRealization | warning | FACE RIG Vol.3 §3.1.5.3.2 (Pitfall), §3.1.5.3.3.1 Single Realization | 같은 Conceptual Entity를 같은 Characteristic 조합으로 realize하는 Logical Entity가 여러 개입니다 (Realization ≠ Generalization) |  |
| G06 | * | G.deprecatedSdm | warning | FACE SDM 3.1.x (Deprecated_Logical_Elements) | 더 이상 사용하지 않는(DEPRECATED) SDM 요소를 참조합니다 |  |
| G07 | conceptual.Entity | G.realizationCompleteness | info | FACE RIG Vol.3 §3.1.5.3.3.2 Down-Selection | LDM/PDM realization이 아직 없습니다 (의도한 down-selection이면 표시하세요) | rule.completeness |
| G08 | logical.Entity | G.realizationCompletenessL | info | FACE RIG Vol.3 §3.1.5.3.3.2 Down-Selection | PDM realization이 아직 없습니다 | rule.completeness |
| G09 | * | G.unboundedRealization | warning | UDDL 1.1 §8.4/§8.5 multiplicityConsistentWithRealization (comment intent) | 무제한(upperBound=-1) multiplicity가 상한이 있는 specialize 대상 Characteristic을 realize합니다 |  |

## 거버넌스 — 1개

| 코드 | context | inv / id | 심각도 | 근거 | 설명 | 설정 |
|---|---|---|---|---|---|---|
| G05 | datamodel.Element | G.ccbBasisElement | info | FACE RIG Vol.3 §5.6, §3.2.2.2.3.2 Pitfall | SDM 확장 요청 대상(CCB 제출 필요)인 basis element입니다 |  |

