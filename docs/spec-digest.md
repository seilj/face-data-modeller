# UDDL 1.1 메타모델 요약 (자동 생성)

출처: UDDL 1.1 Ch.7 EMOF를 그대로 추출한 `src/facemodeler/metamodel/uddl11_emof.xmi`. 도구의 메타모델은 이 파일을 런타임에 읽으므로 이 표와 코드가 항상 일치합니다.

- 메타클래스: UDDL 121개 + FACE 루트 `face.ArchitectureModel` 1개
- 표기: kind = attribute(원시값) / reference(xmi:id 참조, 다중값은 공백 구분) / containment(중첩 요소)

## datamodel

### ConceptualDataModel
`datamodel:ConceptualDataModel` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| element | containment | conceptual.Element | 0..* |  |
| cdm | containment | datamodel.ConceptualDataModel | 0..* |  |

### DataModel
`datamodel:DataModel` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| cdm | containment | datamodel.ConceptualDataModel | 0..* |  |
| ldm | containment | datamodel.LogicalDataModel | 0..* |  |
| pdm | containment | datamodel.PlatformDataModel | 0..* |  |

### Element *(abstract)*
`datamodel:Element` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| name | attribute | String | 1..1 |  |
| description | attribute | String | 1..1 |  |

### LogicalDataModel
`datamodel:LogicalDataModel` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| element | containment | logical.Element | 0..* |  |
| ldm | containment | datamodel.LogicalDataModel | 0..* |  |

### PlatformDataModel
`datamodel:PlatformDataModel` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| element | containment | platform.Element | 0..* |  |
| pdm | containment | datamodel.PlatformDataModel | 0..* |  |

## conceptual

### Association
`conceptual:Association` · super: Entity

| feature | kind | type | mult | default |
|---|---|---|---|---|
| participant | containment | conceptual.Participant | 0..* |  |

### BasisElement *(abstract)*
`conceptual:BasisElement` · super: ComposableElement

### BasisEntity
`conceptual:BasisEntity` · super: Element

### Characteristic *(abstract)*
`conceptual:Characteristic` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| rolename | attribute | String | 1..1 |  |
| lowerBound | attribute | Integer | 1..1 | 1 |
| upperBound | attribute | Integer | 1..1 | 1 |
| specializes | reference | conceptual.Characteristic | 0..1 |  |
| description | attribute | String | 0..1 |  |

### CharacteristicPathNode
`conceptual:CharacteristicPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedCharacteristic | reference | conceptual.Characteristic | 1..1 |  |

### ComposableElement *(abstract)*
`conceptual:ComposableElement` · super: Element

### CompositeQuery
`conceptual:CompositeQuery` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | conceptual.QueryComposition | 2..* |  |
| isUnion | attribute | Boolean | 1..1 |  |

### Composition
`conceptual:Composition` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | conceptual.ComposableElement | 1..1 |  |

### Domain
`conceptual:Domain` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| basisEntity | reference | conceptual.BasisEntity | 0..* |  |

### Element *(abstract)*
`conceptual:Element` · super: Element

### Entity
`conceptual:Entity` · super: ComposableElement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | conceptual.Composition | 0..* |  |
| specializes | reference | conceptual.Entity | 0..1 |  |
| basisEntity | reference | conceptual.BasisEntity | 0..* |  |

### Observable
`conceptual:Observable` · super: BasisElement

### Participant
`conceptual:Participant` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | conceptual.Entity | 1..1 |  |
| sourceLowerBound | attribute | Integer | 1..1 | 0 |
| sourceUpperBound | attribute | Integer | 1..1 | -1 |
| path | containment | conceptual.PathNode | 0..1 |  |

### ParticipantPathNode
`conceptual:ParticipantPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedParticipant | reference | conceptual.Participant | 1..1 |  |

### PathNode *(abstract)*
`conceptual:PathNode` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| node | containment | conceptual.PathNode | 0..1 |  |

### Query
`conceptual:Query` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| specification | attribute | String | 1..1 |  |

### QueryComposition
`conceptual:QueryComposition` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| rolename | attribute | String | 1..1 |  |
| type | reference | conceptual.View | 1..1 |  |

### View *(abstract)*
`conceptual:View` · super: Element

## logical

### AbstractMeasurement *(abstract)*
`logical:AbstractMeasurement` · super: —

### AbstractMeasurementSystem *(abstract)*
`logical:AbstractMeasurementSystem` · super: Element

### AffineConversion
`logical:AffineConversion` · super: Conversion

| feature | kind | type | mult | default |
|---|---|---|---|---|
| conversionFactor | attribute | Float | 1..1 |  |
| offset | attribute | Float | 1..1 |  |

### Association
`logical:Association` · super: Entity

| feature | kind | type | mult | default |
|---|---|---|---|---|
| participant | containment | logical.Participant | 0..* |  |

### Boolean
`logical:Boolean` · super: ValueType

### Character
`logical:Character` · super: ValueType

### Characteristic *(abstract)*
`logical:Characteristic` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| rolename | attribute | String | 1..1 |  |
| lowerBound | attribute | Integer | 1..1 | 1 |
| upperBound | attribute | Integer | 1..1 | 1 |
| specializes | reference | logical.Characteristic | 0..1 |  |
| description | attribute | String | 0..1 |  |

### CharacteristicPathNode
`logical:CharacteristicPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedCharacteristic | reference | logical.Characteristic | 1..1 |  |

### ComposableElement *(abstract)*
`logical:ComposableElement` · super: Element

### CompositeQuery
`logical:CompositeQuery` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | logical.QueryComposition | 2..* |  |
| realizes | reference | conceptual.CompositeQuery | 0..1 |  |
| isUnion | attribute | Boolean | 1..1 |  |

### Composition
`logical:Composition` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | logical.ComposableElement | 1..1 |  |
| realizes | reference | conceptual.Composition | 1..1 |  |

### Constraint
`logical:Constraint` · super: Element

### Conversion
`logical:Conversion` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| destination | reference | logical.ConvertibleElement | 1..1 |  |
| source | reference | logical.ConvertibleElement | 1..1 |  |

### ConvertibleElement *(abstract)*
`logical:ConvertibleElement` · super: Element

### CoordinateSystem
`logical:CoordinateSystem` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| axis | reference | logical.CoordinateSystemAxis | 1..* |  |
| axisRelationshipDescription | attribute | String | 0..1 |  |
| angleEquation | attribute | String | 0..1 |  |
| distanceEquation | attribute | String | 0..1 |  |

### CoordinateSystemAxis
`logical:CoordinateSystemAxis` · super: Element

### Element *(abstract)*
`logical:Element` · super: Element

### Entity
`logical:Entity` · super: ComposableElement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | logical.Composition | 0..* |  |
| realizes | reference | conceptual.Entity | 1..1 |  |
| specializes | reference | logical.Entity | 0..1 |  |

### Enumerated
`logical:Enumerated` · super: ValueType

| feature | kind | type | mult | default |
|---|---|---|---|---|
| label | containment | logical.EnumerationLabel | 1..* |  |
| standardReference | attribute | String | 0..1 |  |

### EnumerationConstraint
`logical:EnumerationConstraint` · super: Constraint

| feature | kind | type | mult | default |
|---|---|---|---|---|
| allowedValue | reference | logical.EnumerationLabel | 1..* |  |

### EnumerationLabel
`logical:EnumerationLabel` · super: Element

### FixedLengthStringConstraint
`logical:FixedLengthStringConstraint` · super: StringConstraint

| feature | kind | type | mult | default |
|---|---|---|---|---|
| length | attribute | Integer | 1..1 |  |

### Integer
`logical:Integer` · super: Numeric

### IntegerConstraint *(abstract)*
`logical:IntegerConstraint` · super: Constraint

### IntegerRangeConstraint
`logical:IntegerRangeConstraint` · super: IntegerConstraint

| feature | kind | type | mult | default |
|---|---|---|---|---|
| lowerBound | attribute | Integer | 1..1 |  |
| upperBound | attribute | Integer | 1..1 |  |

### Landmark
`logical:Landmark` · super: Element

### Measurement
`logical:Measurement` · super: ComposableElement, AbstractMeasurement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| constraint | containment | logical.MeasurementConstraint | 0..* |  |
| measurementAxis | reference | logical.MeasurementAxis | 0..* |  |
| measurementSystem | reference | logical.AbstractMeasurementSystem | 1..1 |  |
| realizes | reference | conceptual.Observable | 1..1 |  |
| attribute | containment | logical.MeasurementAttribute | 0..* |  |

### MeasurementAttribute
`logical:MeasurementAttribute` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | logical.Measurement | 1..1 |  |
| rolename | attribute | String | 1..1 |  |

### MeasurementAxis
`logical:MeasurementAxis` · super: Element, AbstractMeasurement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| valueTypeUnit | reference | logical.ValueTypeUnit | 0..* |  |
| measurementSystemAxis | reference | logical.MeasurementSystemAxis | 1..1 |  |
| constraint | containment | logical.MeasurementConstraint | 0..* |  |
| realizes | reference | conceptual.Observable | 0..1 |  |

### MeasurementConstraint
`logical:MeasurementConstraint` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| constraintText | attribute | String | 1..1 |  |

### MeasurementConversion
`logical:MeasurementConversion` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| equation | attribute | String | 1..* |  |
| conversionLossDescription | attribute | String | 0..1 |  |
| source | reference | logical.Measurement | 1..1 |  |
| target | reference | logical.Measurement | 1..1 |  |

### MeasurementSystem
`logical:MeasurementSystem` · super: AbstractMeasurementSystem

| feature | kind | type | mult | default |
|---|---|---|---|---|
| measurementSystemAxis | reference | logical.MeasurementSystemAxis | 1..* |  |
| coordinateSystem | reference | logical.CoordinateSystem | 1..1 |  |
| referencePoint | containment | logical.ReferencePoint | 0..* |  |
| externalStandardReference | attribute | String | 0..1 |  |
| orientation | attribute | String | 0..1 |  |
| constraint | containment | logical.MeasurementConstraint | 0..* |  |

### MeasurementSystemAxis
`logical:MeasurementSystemAxis` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| axis | reference | logical.CoordinateSystemAxis | 1..1 |  |
| defaultValueTypeUnit | reference | logical.ValueTypeUnit | 1..* |  |
| constraint | containment | logical.MeasurementConstraint | 0..* |  |

### MeasurementSystemConversion
`logical:MeasurementSystemConversion` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| source | reference | logical.MeasurementSystem | 1..1 |  |
| target | reference | logical.MeasurementSystem | 1..1 |  |
| equation | attribute | String | 1..* |  |
| conversionLossDescription | attribute | String | 0..1 |  |

### Natural
`logical:Natural` · super: Numeric

### NonNegativeReal
`logical:NonNegativeReal` · super: Numeric

### Numeric *(abstract)*
`logical:Numeric` · super: ValueType

### Participant
`logical:Participant` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | logical.Entity | 1..1 |  |
| realizes | reference | conceptual.Participant | 1..1 |  |
| sourceLowerBound | attribute | Integer | 1..1 | 0 |
| sourceUpperBound | attribute | Integer | 1..1 | -1 |
| path | containment | logical.PathNode | 0..1 |  |

### ParticipantPathNode
`logical:ParticipantPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedParticipant | reference | logical.Participant | 1..1 |  |

### PathNode *(abstract)*
`logical:PathNode` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| node | containment | logical.PathNode | 0..1 |  |

### Query
`logical:Query` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| realizes | reference | conceptual.Query | 0..1 |  |
| specification | attribute | String | 1..1 |  |

### QueryComposition
`logical:QueryComposition` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| realizes | reference | conceptual.QueryComposition | 0..1 |  |
| rolename | attribute | String | 1..1 |  |
| type | reference | logical.View | 1..1 |  |

### Real
`logical:Real` · super: Numeric

### RealConstraint *(abstract)*
`logical:RealConstraint` · super: Constraint

### RealRangeConstraint
`logical:RealRangeConstraint` · super: RealConstraint

| feature | kind | type | mult | default |
|---|---|---|---|---|
| lowerBound | attribute | Float | 1..1 |  |
| upperBound | attribute | Float | 1..1 |  |
| lowerBoundInclusive | attribute | Boolean | 1..1 | true |
| upperBoundInclusive | attribute | Boolean | 1..1 | true |

### ReferencePoint
`logical:ReferencePoint` · super: Element

| feature | kind | type | mult | default |
|---|---|---|---|---|
| referencePointPart | containment | logical.ReferencePointPart | 1..* |  |
| landmark | reference | logical.Landmark | 1..1 |  |

### ReferencePointPart
`logical:ReferencePointPart` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| axis | reference | logical.MeasurementSystemAxis | 0..1 |  |
| value | attribute | String | 1..1 |  |
| valueTypeUnit | reference | logical.ValueTypeUnit | 0..1 |  |

### RegularExpressionConstraint
`logical:RegularExpressionConstraint` · super: StringConstraint

| feature | kind | type | mult | default |
|---|---|---|---|---|
| expression | attribute | String | 1..1 |  |

### StandardMeasurementSystem
`logical:StandardMeasurementSystem` · super: AbstractMeasurementSystem

| feature | kind | type | mult | default |
|---|---|---|---|---|
| referenceStandard | attribute | String | 1..1 |  |

### String
`logical:String` · super: ValueType

### StringConstraint *(abstract)*
`logical:StringConstraint` · super: Constraint

### Unit
`logical:Unit` · super: ConvertibleElement

### ValueType *(abstract)*
`logical:ValueType` · super: Element

### ValueTypeUnit
`logical:ValueTypeUnit` · super: Element, AbstractMeasurement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| unit | reference | logical.Unit | 1..1 |  |
| valueType | reference | logical.ValueType | 1..1 |  |
| constraint | containment | logical.Constraint | 0..1 |  |

### View *(abstract)*
`logical:View` · super: Element

## platform

### Array
`platform:Array` · super: Primitive

| feature | kind | type | mult | default |
|---|---|---|---|---|
| size | attribute | Integer | 0..1 |  |

### Association
`platform:Association` · super: Entity

| feature | kind | type | mult | default |
|---|---|---|---|---|
| participant | containment | platform.Participant | 0..* |  |

### Boolean
`platform:Boolean` · super: Primitive

### BoundedString
`platform:BoundedString` · super: StringType

| feature | kind | type | mult | default |
|---|---|---|---|---|
| maxLength | attribute | Integer | 1..1 |  |

### Char
`platform:Char` · super: CharType

### CharArray
`platform:CharArray` · super: StringType

| feature | kind | type | mult | default |
|---|---|---|---|---|
| length | attribute | Integer | 1..1 |  |

### CharType *(abstract)*
`platform:CharType` · super: Primitive

### Characteristic *(abstract)*
`platform:Characteristic` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| rolename | attribute | String | 1..1 |  |
| upperBound | attribute | Integer | 1..1 | 1 |
| lowerBound | attribute | Integer | 1..1 | 1 |
| specializes | reference | platform.Characteristic | 0..1 |  |
| description | attribute | String | 0..1 |  |

### CharacteristicPathNode
`platform:CharacteristicPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedCharacteristic | reference | platform.Characteristic | 1..1 |  |

### ComposableElement *(abstract)*
`platform:ComposableElement` · super: Element

### CompositeQuery
`platform:CompositeQuery` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | platform.QueryComposition | 2..* |  |
| realizes | reference | logical.CompositeQuery | 0..1 |  |
| isUnion | attribute | Boolean | 1..1 |  |

### Composition
`platform:Composition` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | platform.ComposableElement | 1..1 |  |
| realizes | reference | logical.Composition | 1..1 |  |
| precision | attribute | Float | 0..1 |  |

### Double
`platform:Double` · super: Real

### Element *(abstract)*
`platform:Element` · super: Element

### Entity
`platform:Entity` · super: ComposableElement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| composition | containment | platform.Composition | 0..* |  |
| realizes | reference | logical.Entity | 1..1 |  |
| specializes | reference | platform.Entity | 0..1 |  |

### Enumeration
`platform:Enumeration` · super: Primitive

### Fixed
`platform:Fixed` · super: Real

| feature | kind | type | mult | default |
|---|---|---|---|---|
| digits | attribute | Integer | 1..1 |  |
| scale | attribute | Integer | 1..1 |  |

### Float
`platform:Float` · super: Real

### Integer *(abstract)*
`platform:Integer` · super: Number

### Long
`platform:Long` · super: Integer

### LongDouble
`platform:LongDouble` · super: Real

### LongLong
`platform:LongLong` · super: Integer

### Number *(abstract)*
`platform:Number` · super: Primitive

### Octet
`platform:Octet` · super: Primitive

### Participant
`platform:Participant` · super: Characteristic

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | platform.Entity | 1..1 |  |
| realizes | reference | logical.Participant | 1..1 |  |
| sourceLowerBound | attribute | Integer | 1..1 | 0 |
| sourceUpperBound | attribute | Integer | 1..1 | -1 |
| path | containment | platform.PathNode | 0..1 |  |

### ParticipantPathNode
`platform:ParticipantPathNode` · super: PathNode

| feature | kind | type | mult | default |
|---|---|---|---|---|
| projectedParticipant | reference | platform.Participant | 1..1 |  |

### PathNode *(abstract)*
`platform:PathNode` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| node | containment | platform.PathNode | 0..1 |  |

### PlatformDataType *(abstract)*
`platform:PlatformDataType` · super: ComposableElement

| feature | kind | type | mult | default |
|---|---|---|---|---|
| realizes | reference | logical.AbstractMeasurement | 1..1 |  |

### Primitive *(abstract)*
`platform:Primitive` · super: PlatformDataType

### Query
`platform:Query` · super: View

| feature | kind | type | mult | default |
|---|---|---|---|---|
| realizes | reference | logical.Query | 0..1 |  |
| specification | attribute | String | 1..1 |  |

### QueryComposition
`platform:QueryComposition` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| rolename | attribute | String | 1..1 |  |
| realizes | reference | logical.QueryComposition | 0..1 |  |
| type | reference | platform.View | 1..1 |  |

### Real *(abstract)*
`platform:Real` · super: Number

### Sequence
`platform:Sequence` · super: Primitive

| feature | kind | type | mult | default |
|---|---|---|---|---|
| maxSize | attribute | Integer | 0..1 |  |

### Short
`platform:Short` · super: Integer

### String
`platform:String` · super: StringType

### StringType *(abstract)*
`platform:StringType` · super: Primitive

### Struct
`platform:Struct` · super: PlatformDataType

| feature | kind | type | mult | default |
|---|---|---|---|---|
| member | containment | platform.StructMember | 2..* |  |

### StructMember
`platform:StructMember` · super: —

| feature | kind | type | mult | default |
|---|---|---|---|---|
| type | reference | platform.PlatformDataType | 1..1 |  |
| rolename | attribute | String | 1..1 |  |
| precision | attribute | Float | 0..1 |  |
| realizes | reference | logical.MeasurementAttribute | 0..1 |  |

### ULong
`platform:ULong` · super: UnsignedInteger

### ULongLong
`platform:ULongLong` · super: UnsignedInteger

### UShort
`platform:UShort` · super: UnsignedInteger

### UnsignedInteger *(abstract)*
`platform:UnsignedInteger` · super: Integer

### View *(abstract)*
`platform:View` · super: Element

