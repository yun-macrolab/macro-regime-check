# 연준 입체 지도 — 만든 법과 모형의 근거

화면은 `site/fed-map.html` · `fed-map.css` · `fed-map.js`이고 이 파일들이 원본이다(따로 빌드하지 않는다). 사람 · 지구 · 지도 자료는 인물 페이지의 `people-data.js`, 발언은 `data/people_remarks.json`을 함께 쓴다.

## 고칠 때

- **사람 · 투표권 · 성향 · 총재가 바뀌면** `people-data.js`만 고친다. 지도는 따라온다
- **나라 밖 이력에 새 도시가 나오면** `fed-map.js`의 `ABROAD`에 더한다(테스트가 알려 준다)
- **발언 파일의 꼴이 바뀌면** `people.js`와 `fed-map.js`의 `RM` · `rm*` · `checkRemarks`를 글자까지 같게 고친다
- **건물 모양**은 `fed-map.js`의 `LOOK`(번호 = 지구, 0 = 이사회). 단위는 미터, x는 동쪽 · y는 북쪽 · z는 위, 정면은 -y
- **걸어온 길의 작은 건물**은 `fed-map.js`의 `SMALL`(학교 · 학계 · 회사 · 정부 · 집 · 기타). 실제 모습이 아니라 종류를 나타내는 표시라 근거 자료가 없다. 이력에 새 종류가 생기면 `KIND`와 `SMALL`에 함께 더한다(테스트가 알려 준다)
- 모양을 고친 뒤에는 브라우저로 PC(1440×860 · 1280×720)와 휴대폰 크기에서 이름표 13개와 첫 화면 시간을 본다. 기준은 휴대폰 크기 · CPU 4배 느리게에서 첫 화면 4초 이하, 초당 30장 이상이다

## three.js 묶음 다시 만들기

`site/vendor-three.js`는 three.js 0.188.0에서 쓰는 것만 묶은 것이다. 저장소 밖 폴더에서 `npm install three@0.188.0 esbuild` 뒤, 아래 내용을 `entry.js`로 두고 `npx esbuild entry.js --bundle --minify --format=iife --global-name=THREE --legal-comments=inline --outfile=vendor-three.js`. 맨 위에 지금 파일의 첫 줄(라이선스 주석)을 다시 붙인다. 판을 올리면 이 문서와 THIRD_PARTY_NOTICES.md의 번호도 함께 고치고, `scripts/test_site_origin.py`의 허용 횟수가 그대로인지 본다.

```js
export { Scene, Fog, PerspectiveCamera, WebGLRenderer, Mesh, Group, Object3D, ExtrudeGeometry, ShapeGeometry, TorusGeometry, CylinderGeometry, BoxGeometry, SphereGeometry, PlaneGeometry, BufferGeometry, Float32BufferAttribute, LineSegments, LineBasicMaterial, MeshStandardMaterial, MeshBasicMaterial, ShaderMaterial, Shape, Vector2, Vector3, Matrix4, Quaternion, Color, DirectionalLight, HemisphereLight, Raycaster, QuadraticBezierCurve3, PMREMGenerator, BackSide, CircleGeometry, RingGeometry, CanvasTexture, PCFShadowMap, ACESFilmicToneMapping, AdditiveBlending, DoubleSide } from "three";
export { OrbitControls } from "three/addons/controls/OrbitControls.js";
export { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
export { Line2 } from "three/addons/lines/Line2.js";
export { LineGeometry } from "three/addons/lines/LineGeometry.js";
export { LineMaterial } from "three/addons/lines/LineMaterial.js";
```

## 모형의 근거(2027-01-01)

사진과 측량 자료는 모양을 보고 재는 데만 썼고, 저장소와 화면에 싣지 않는다.

윤곽: © OpenStreetMap contributors(ODbL 1.0). **공식** = 연은·설계사 글, **2차** = 그 밖의 글, **사진** = 위키미디어 공개 사진을 눈으로 본 것(모형과 화면에 사진을 쓰지 않는다), **어림** = 잰 값이 없어 사진 비율로 정한 값.

| 곳 | 특징 | 근거 | 어림하거나 뺀 것 |
|---|---|---|---|
| 이사회 | H자 몸체 | 2차 "in the shape of the letter H" [1] | |
| | 현관 위의 대리석 독수리 | 공식 "the eagle sculpture above the Constitution Avenue entrance" [2], 2차 "marble eagle" [3] | 생김새는 사진을 보고 단순하게 |
| | 사각 기둥 둘과 양 끝 벽기둥, 그 위로 솟은 민벽, 계단, 위아래로 긴 창 | 사진 [4]. 글로 된 근거는 찾지 못했다 | 기둥·창·층 높이는 어림. 전체 높이 25.9m는 OSM |
| | 흰 벽 | 사진, 2차 "marble exterior" [3] | 위키백과는 분홍 화강암이라고 적어 서로 다르다 |
| | 뺀 것 | 공사로 안뜰 두 곳을 메우는 증축 — "five-story infill additions" [5] | 완공 모습을 확인하지 못해 공사 전 모습이다 |
| 보스턴 | 두 기둥 사이에 걸린 탑 | 공식 "140-foot bridge 'suspended' in the air between two end cores" [6] | 기둥 폭은 어림 |
| | 아래의 트러스와 트인 공간 | 설계사 "a 3-story deep truss spans between the legs at each end" [7] | 트인 높이 22m는 어림 |
| | 차양 띠 | 공식 "aluminum spandrels or 'eye-brows'" [6], 2차 별명 '빨래판' [8] | 27단은 어림(사무층 수는 자료마다 다르다) |
| | 은빛 알루미늄 | 공식 "natural anodized aluminum" [6] | |
| 미니애폴리스 | 광장을 보는 유리 곡면 | 2차(시공사) "an expansive curved glass wall looking upon an outdoor plaza" [9] | 유리 높이는 아래 표에서 다시 쟀다 |
| | 모서리 시계탑 | 2차(스타트리뷴) 검색 요약에서 "clock tower", 원문은 열지 못했다. 자리와 모양은 사진 [10] | 높이는 어림 |
| | 베이지색 돌벽 | 2차 "brick, stone, and precast concrete" [9], 색은 사진 | |
| | 뺀 것 | 뒤로 길게 이어지는 운영동(공식 "four-story, terraced operations center" [11]) | 넣으면 본동이 작아진다 |

[1] https://en.wikipedia.org/wiki/Eccles_Building
[2] https://www.federalreserve.gov/aboutthefed/aroundtheboard/history-buildings.htm
[3] https://historicsites.dcpreservation.org/items/show/1134
[4] 위키미디어 Category:Eccles Building, Marriner S. Eccles Federal Reserve Board Building.jpg 등
[5] https://www.ncpc.gov/review/project/8113/
[6] https://www.bostonfed.org/about-the-boston-fed/our-history.aspx
[7] https://www.lemessurier.com/project/federal-reserve-bank-of-boston
[8] https://en.wikipedia.org/wiki/Federal_Reserve_Bank_Building_(Boston)
[9] https://enclos.com/project/federal-reserve-bank-of-minneapolis-headquarters-and-operations-center/
[10] 위키미디어 Federal Reserve Bank of Minneapolis building 3~5.jpg, Federal Reserve-9th district-20081004.jpg
[11] https://www.minneapolisfed.org/article/1997/federal-reserve-bank-moves-to-new-site

## 나머지 열 곳 (같은 날 다시 조사해 고침)

**측정** = 공개 라이다(USGS 3DEP)에서 직접 잰 지붕 높이. 가까운 땅의 중앙값이 기준이고 오차는 1~2m, 경사진 땅에서는 더 클 수 있다. 창·층·기둥의 크기와 칸 수는 사진 비율로 정한 **어림**이다. 뉴욕만 OSM 윤곽을 쓰고, 나머지는 정면을 앞에 둔 단순한 몸체라 방위가 실제와 다르다.

| 곳 | 높이와 층단 | 겉모습을 본 사진 | 어림하거나 뺀 것 |
|---|---|---|---|
| 뉴욕 | 측정: 처마 50m, 그 위가 4m 물러나 69m, 안쪽 77m. OSM의 50.7m는 처마 높이였다 | 위키미디어 2013 Federal Reserve Bank of New York from west / from William Street, 2015 … from west, 33 Liberty Street IMG 9058 | 둥근 탑의 자리와 크기 |
| 필라델피아 | 앞선 측정: 주 지붕 41m, 옥상 51m | Federal Reserve Bank Building Philadelphia.jpg | 안뜰과 동서쪽 낮은 부분은 뺐다 |
| 클리블랜드 | 측정: 처마 50~52m, 물러난 회랑 위 지붕 59~62m, 옥상 64~69m | Federal Reserve Bank — Cleveland, Ohio.jpg, … LCCN2010630382.jpg, … (28812473477), ClevelandFed.jpg | 이어 지은 8층 건물은 뺐다. 지붕의 초록색은 어림 |
| 리치먼드 | 측정: 120m, 한 변 약 46m. CTBUH 119.8m와 맞는다 | Federal Reserve Bank building -01- (9741337905), Federal Reserve Bank (9743593608) | 살의 수, 기둥 부분의 모양 |
| 애틀랜타 | 앞선 측정: 탑 49m, 모서리 60m, 별관 16m | FedReserve Atlanta.jpg, Federal Reserve Bank of Atlanta Headquarters.jpg | 별관 길이를 줄였다. 옛 기둥의 높이와 자리 |
| 시카고 | 측정: 정면 폭 약 52m, 물러남 없이 71~72m, 옥상 85~90m, 현관 20~21m. 층수는 공식 17층 [12] | 20120929 Federal Reserve Building of Chicago.JPG, ChicagoFedblgd.JPG, … (9179351109) | 깊이 96m를 76m로 줄였다 |
| 세인트루이스 | 측정: 본관 30m(물러남 없음), 옥상 48m와 37m, 현관동 13m. 석회암·화강암은 공식 [13], 문장 지름 7피트와 2000년대 현관동도 공식 [14] | builtstlouis.net의 사진 9장 [15], 위키미디어 Federal Reserve Bank of St. Louis building.jpg | 뒤쪽 안뜰과 북쪽 약 34m를 뺐다. 현관동 위 창의 자리. 현관동이 생긴 뒤의 낮 정면 사진은 받지 못했다 |
| 미니애폴리스 | 측정: 유리 동 42m, 돌벽 동 49m, 낮은 동 14m. 전에 쓴 30.5m(시공사 100피트)는 건물 높이가 아니었다 | 위 표와 같다 | 시계탑 꼭대기 약 57m는 측정점이 적다 |
| 캔자스시티 | 측정: 탑 74~75m(앞면 일부 66m), 낮은 동 14m, 탑 폭 46m. CTBUH 76.2m | Federal Reserve building in Kansas City, MO 001.jpeg | 꺾인 지붕선은 사진을 따랐다. 뒷면은 어림, 주차장은 뺐다 |
| 댈러스 | 측정: 유리 탑 약 67m, 옥상 약 76m, 돌벽 꼭대기 약 88m, 낮은 동 50·33·24·14m. 탑의 점은 원자료에서 잡음(18)으로 분류돼 있어 따로 넣어 쟀다. CTBUH 77.1m는 옥상 높이로 보인다(추정) | KPF 사진 4장 [16], Federal Reserve Bank of Dallas 2.jpg | 안뜰과 낮은 동의 깊이를 줄였다. 둥근 별채는 뺐다 |
| 샌프란시스코 | 측정: 회랑 12m, 앞면이 10m가량 물러나며 60m까지 오른다, 옥상 63m, 뒤쪽 낮은 동 17~23m | Federal Reserve Bank, San Francisco.jpg, FED - panoramio.jpg, Federal Reserve Bank of San Francisco - panoramio.jpg | 뒤쪽 깊이를 줄였다. 회랑 칸 수 |
| 이사회(확인) | 측정: 가운데 약 25m, 날개 17m. OSM 25.9m와 맞는다 | 위 표와 같다 | |

[12] https://www.chicagofed.org/utilities/about-us/our-building
[13] https://www.stlouisfed.org/annual-report/2013/symbol
[14] https://www.stlouisfed.org/open-vault/2019/june/why-state-seals-st-louis-fed-building
[15] https://builtstlouis.net/opos/fedreserve.html
[16] https://www.kpf.com/project/federal-reserve-bank-of-dallas

라이다 자료(USGS 3DEP, EPT): NY_NewYorkCity, OH_Statewide_Phase1_1_2019, USGS_LPC_VA_Sandy_2014_LAS_2015, USGS_LPC_IL_4County_Cook_2017_LAS_2019, USGS_LPC_MO_StLouis_2017_LAS_2018, MN_CentralMissRiver_4_B22, KS_Statewide_B16_2018, TX_Pecos_Dallas_B3_2018, CA_SanFrancisco_1_B23, USGS_LPC_MD_VA_Sandy_NCR_2014_LAS_2015.
