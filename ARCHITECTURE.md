# ARCHITECTURE.md

# Kiến trúc kỹ thuật và quy tắc thiết kế dự án

> Tài liệu định hướng cho AI Agent và developer. Đây là kiến trúc mục
> tiêu, không phải khẳng định rằng mọi thành phần đã tồn tại trong
> source code. Trước khi sửa code, hãy đối chiếu tài liệu này với
> repository thực tế.

## 1. Thông tin dự án

### 1.1. Định hướng

Game kết hợp hai nhóm thiết kế:

-   Colony simulation theo hướng RimWorld: mỗi cư dân có nhu cầu, kỹ
    năng, sức khỏe, tâm trạng, hành trang, lịch sinh hoạt, công việc và
    khả năng tự ra quyết định.
-   RTS theo hướng Age of Empires: người chơi quản lý tài nguyên, xây
    dựng, sản xuất, nghiên cứu, mở rộng lãnh thổ và điều khiển quân đội
    theo thời gian thực.

Ba quy mô mô phỏng: 1. Cá nhân: nhân vật, nhu cầu, kỹ năng, sức khỏe,
trang bị, công việc. 2. Thuộc địa: dân số, công trình, kho, nông nghiệp,
sản xuất, kinh tế và quân đội. 3. Thế giới: bản đồ khu vực, biome, phe
phái, khu định cư, ngoại giao, thương mại và sự kiện.

Nguyên tắc cốt lõi: một nhân vật có thể vừa là cư dân có đời sống riêng,
vừa là worker hoặc combat unit. Tránh tạo hai hệ thống nhân vật độc lập
nếu có thể dùng chung nền tảng Entity/Unit với các component hoặc
capability khác nhau.

### 1.2. Công nghệ và trạng thái đã biết

Các đoạn source đã thấy cho thấy dự án dùng Python và Pygame. Một số
module đã xuất hiện gồm `api.py`, `ai.py`, `script.py`. Không được suy
đoán thêm framework, cấu trúc package, entry point, hệ thống asset hoặc
thư viện khác khi chưa kiểm tra repository.

Các năng lực đã được ghi nhận trong lần rà soát trước, nhưng phải xác
minh lại trong code: - Grid map 2D, terrain soil/grass/sand/water. - Map
generator có seed, sông và hồ. - Trees, rocks và resource nodes. -
Weighted A\* pathfinding. - Camera di chuyển bằng WASD. - Chọn đơn vị và
nhóm, formation, lệnh move/stop. - Melee/ranged combat và projectile. -
AI đối thủ cơ bản. - Tuyển dân, lính, cung thủ và hàng đợi huấn luyện. -
Building có HP, phân công worker, khai thác gỗ/đá, patrol. - Minimap,
map editor, debug grid/path. - Fixed-step simulation, resource cache,
Event Bus và System Scheduler.

Không xem danh sách trên là bằng chứng kiểm thử. Chỉ chuyển trạng thái
sang DONE sau khi chạy và kiểm tra gameplay.

## 2. Quy tắc bắt buộc cho AI Agent

1.  Đọc toàn bộ repository, README, cấu hình, test và asset manifest
    trước khi sửa.
2.  Xác định entry point, module graph, dữ liệu runtime và luồng cập
    nhật hiện tại.
3.  Không viết lại hệ thống đang hoạt động chỉ vì muốn áp dụng kiến trúc
    mới.
4.  Không đổi engine, framework, ngôn ngữ hoặc cấu trúc package nếu chưa
    được người dùng phê duyệt.
5.  Không tạo file trùng chức năng. Tìm kiếm trước khi tạo class,
    service, manager, event hoặc data definition mới.
6.  Giữ tương thích với các module cũ. Nếu cần đổi API, tìm toàn bộ nơi
    gọi và cập nhật đồng bộ.
7.  Tách dữ liệu định nghĩa khỏi logic xử lý. Không hard-code thông số
    của từng loại cây, công trình, vật phẩm hoặc đơn vị vào nhiều nơi.
8.  Dùng ID ổn định cho đối tượng cần tham chiếu hoặc lưu game.
9.  Mọi hệ thống có thay đổi trạng thái phải có cách kiểm thử.
10. Mỗi thay đổi phải có phạm vi nhỏ, kiểm thử ngay, rồi mới chuyển
    bước.
11. Không xóa asset, save, map, config hoặc dữ liệu người dùng khi chưa
    có bản sao và phê duyệt.
12. Khi tài liệu mâu thuẫn với code thực tế, báo cáo sự khác biệt và đề
    xuất hướng xử lý. Không tự ý chọn một bên.
13. Nếu thiếu thông tin có ảnh hưởng lớn đến kiến trúc, hỏi người dùng.
    Với chi tiết nhỏ, chọn giải pháp ít phá vỡ code nhất và ghi lại giả
    định.
14. Không tuyên bố hoàn thành nếu chỉ tạo class hoặc UI giả mà chưa chạy
    được trong game.

## 3. Kiến trúc logic mục tiêu

Đây là cách chia trách nhiệm. Tên thư mục và class thực tế phải theo quy
ước hiện có của dự án.

### 3.1. Presentation Layer

Chịu trách nhiệm hiển thị và nhận input: - Main HUD, resource bar,
clock/speed controls. - Selection panel cho unit, group, building,
resource và item. - Build menu, technology tree, job priorities, storage
filters. - Minimap, notification panel, overlays. - Map editor và debug
overlays.

Không đặt luật kinh tế, tính sát thương, quyết định AI hoặc lưu dữ liệu
mô phỏng trực tiếp trong code vẽ giao diện.

### 3.2. Input and Command Layer

Chuyển thao tác người chơi thành command có cấu trúc: -
Select/deselect. - Move, stop, attack, patrol, guard, follow. - Gather,
build, interact, haul. - Place blueprint, cancel blueprint. - Set work
priority, allowed area, storage filter. - Pause, change simulation
speed.

Command phải xác thực mục tiêu và điều kiện trước khi tác động vào
simulation. Lệnh trực tiếp có ưu tiên cao hơn công việc tự động, ngoại
trừ quy tắc sinh tồn hoặc an toàn được thiết kế rõ ràng.

### 3.3. Simulation Layer

Chứa luật gameplay: - World/Map. - Entity/Unit/Animal/Building/Prop. -
Movement/Pathfinding. - Job/Work/Reservation. -
Needs/Skills/Mood/Health. - Inventory/Items/Storage/Hauling. -
Resource/Economy/Crafting/Production. - Construction/Room/Zone. -
Farming/Animal. - Technology/Progression. - Combat/Military. -
Faction/Diplomacy/Settlement. - Weather/Environment/Event/Storyteller.

Các hệ thống mô phỏng không phụ thuộc trực tiếp vào widget hoặc đối
tượng giao diện.

### 3.4. Data Definition Layer

Lưu định nghĩa có thể cấu hình: - Terrain definitions. - Biome
definitions. - Prop/resource definitions. - Unit/character archetypes. -
Traits, skills, needs tuning. - Item definitions. - Building
definitions. - Recipes and production rules. - Technologies. - Combat
parameters. - Events and storyteller profiles.

Mỗi definition cần ID duy nhất, schema rõ ràng, giá trị mặc định hợp lệ
và kiểm tra dữ liệu đầu vào. Dùng định dạng phù hợp với dự án hiện tại,
không tự đổi định dạng hàng loạt.

### 3.5. Persistence Layer

Chịu trách nhiệm: - Save/load world state. - Save schema version. -
Migrations giữa phiên bản. - Kiểm tra dữ liệu thiếu hoặc sai. - Tạo save
tạm và thay thế save chính an toàn. - Xử lý save hỏng bằng thông báo rõ
ràng, không âm thầm ghi đè.

### 3.6. Infrastructure Layer

Các dịch vụ dùng chung: - Event Bus. - System Scheduler. - Clock/time
manager. - ID generation. - Logging and diagnostics. - Random number
generator có seed. - Spatial queries, chunk manager và cache. -
Profiling/performance metrics.

Không biến một manager toàn cục thành nơi chứa toàn bộ gameplay. Mỗi
service phải có phạm vi trách nhiệm cụ thể.

## 4. Mô hình đối tượng

### 4.1. Phân biệt Tile, Prop và Entity

-   Tile: lớp nền của một ô. Chứa terrain, elevation, fertility,
    moisture, temperature modifiers, movement/building rules.
-   Prop: vật thể môi trường thường gắn với ô hoặc vùng nhỏ. Ví dụ cây,
    bụi, đá trang trí, mỏ tài nguyên, tàn tích. Prop có thể có hoặc
    không có hành vi.
-   Entity: đối tượng runtime có danh tính và trạng thái. Ví dụ pawn,
    animal, building, projectile, caravan, vehicle.

Không gộp ba loại thành một class khổng lồ. Nếu code hiện tại dùng mô
hình khác, chỉ chuyển đổi khi có kế hoạch migration và lợi ích rõ ràng.

### 4.2. Entity và component/capability

Ưu tiên tái sử dụng các capability: - Position / Footprint. - Health /
Damageable. - Movement / PathAgent. - Inventory / Equipment. - Needs /
Skills / Traits. - Workable / JobController. - Storage. - Production. -
Combatant. - Ownership / Faction. - Interaction.

Không bắt buộc phải triển khai ECS đầy đủ. Có thể dùng class composition
hoặc component pattern phù hợp với quy mô và kiến trúc hiện tại. Mục
tiêu là tránh kế thừa sâu và tránh class riêng cho từng biến thể dữ
liệu.

### 4.3. Định danh và tham chiếu

-   Mỗi đối tượng persistent có ID ổn định.
-   Không dùng vị trí ô làm ID lâu dài cho đối tượng có thể di chuyển.
-   Reference phải được kiểm tra khi target bị xóa hoặc unload.
-   Khi load save, khôi phục ID trước khi khôi phục quan hệ giữa các đối
    tượng.

## 5. World và Map

### 5.1. Local Map

Local Map là nơi diễn ra xây dựng, sinh hoạt, sản xuất, khai thác và
chiến đấu. Bản đồ dạng grid 2D. Mỗi cell cần cung cấp dữ liệu nền và
truy vấn: - Terrain type. - Elevation hoặc height level nếu hệ thống hỗ
trợ. - Walkability và movement cost. - Buildability. -
Fertility/moisture khi dùng cho nông nghiệp. - Occupancy hoặc references
đến object chiếm chỗ. - Visibility/exploration state.

### 5.2. Terrain và Biome

Terrain định nghĩa luật ở cấp ô. Biome định nghĩa môi trường ở cấp
vùng: - Temperature range. - Rainfall/moisture. - Terrain
distribution. - Vegetation and animal tables. - Resource distribution. -
Seasonal modifiers.

Không hard-code tất cả terrain vào thuật toán map. Ưu tiên data
definitions và validation.

### 5.3. Map generation

Quy trình mục tiêu: 1. Nhận world seed và map parameters. 2. Tạo
height/landform. 3. Tạo water bodies và rivers. 4. Phân vùng biome. 5.
Phân phối terrain. 6. Đặt resources, props, flora và fauna. 7. Tạo điểm
bắt đầu, khu định cư và điểm quan tâm. 8. Chạy validation: đường tiếp
cận, tài nguyên thiết yếu, vùng bắt đầu hợp lệ. 9. Lưu seed và các tham
số để tái tạo.

Cùng seed và cùng phiên bản thuật toán phải cho kết quả xác định. Nếu
thuật toán thay đổi giữa phiên bản, ghi rõ map-generation version.

### 5.4. Chunking

Chỉ triển khai chunking khi profiling cho thấy cần thiết hoặc khi quy mô
world yêu cầu. Chunk cần quản lý: - Cell data. - Entity/Prop
references. - Active/inactive state. - Dirty state. - Serialization. -
Spatial lookup.

Không unload đối tượng đang thực hiện job, chiến đấu hoặc có trạng thái
cần mô phỏng nếu chưa có quy tắc lưu trạng thái an toàn.

## 6. Simulation clock và scheduler

-   Tách render frame rate khỏi simulation tick.
-   Simulation dùng fixed timestep hoặc scheduler có kiểm soát.
-   Pause dừng simulation state changes, nhưng vẫn cho phép UI, camera,
    selection và planning.
-   Normal/fast/very fast là hệ số tốc độ mô phỏng, không làm sai thứ tự
    sự kiện.
-   Mỗi hệ thống có tần suất cập nhật phù hợp. Movement/combat cần phản
    hồi nhanh hơn needs, economy audit hoặc world events.
-   Tránh cập nhật mọi entity ở mọi frame.
-   Hệ thống có thứ tự phụ thuộc phải khai báo hoặc được điều phối rõ
    ràng.

Thứ tự logic tham khảo mỗi tick: 1. Thu nhận command. 2. Kiểm tra
command và cập nhật order. 3. Cập nhật nhu cầu/sức khỏe đến hạn. 4. Cập
nhật job selection/reservation. 5. Cập nhật movement. 6. Cập nhật
interaction/work progress. 7. Áp dụng economy/resource changes. 8. Cập
nhật combat/projectiles. 9. Phát event và notification. 10. Đánh dấu dữ
liệu cần save/render.

Thứ tự cuối cùng phải căn cứ vào code hiện tại và tránh cập nhật hai lần
cùng một trạng thái.

## 7. Job System và AI

### 7.1. Job lifecycle

Job có vòng đời chuẩn:
`Created -> Available -> Reserved -> InProgress -> Completed` Các nhánh
kết thúc khác: `Cancelled`, `Failed`, `Blocked`, `Expired`.

Job cần: - ID, type, target, work amount. - Required
skill/tool/materials. - Allowed area and faction rules. - Priority and
urgency. - Reservation policy. - Failure reason. - Progress and
timestamps nếu cần save.

### 7.2. Job selection

Quy trình: 1. Lấy các job khả dụng. 2. Lọc theo work type được bật. 3.
Kiểm tra priority của pawn. 4. Kiểm tra skill, health, needs, tool và
allowed area. 5. Kiểm tra target và path reachability. 6. Chấm điểm theo
priority, urgency, distance, skill và thời gian chờ. 7. Reserve
atomically. 8. Thực hiện job. 9. Hoàn tất hoặc giải phóng reservation
khi thất bại.

Không để hai worker nhận cùng một mục tiêu độc quyền. Job hỗ trợ nhiều
worker phải khai báo rõ capacity.

### 7.3. Direct orders

Lệnh trực tiếp được ưu tiên hơn job tự động. Khi nhận lệnh mới: - Xác
định có hủy, tạm dừng hay xếp hàng order cũ. - Giải phóng reservation cũ
đúng cách. - Kiểm tra lệnh hợp lệ. - Không cho phép command tạo trạng
thái bất khả thi.

## 8. Economy, item và inventory

Tài nguyên không được biến mất khi khai thác hoặc vận chuyển. Luồng
chuẩn:
`Resource Node -> Item Stack/Carried Stack -> Storage/Production/Consumption/Trade`.

Mỗi item definition có thể gồm: - ID, display name, category. - Stack
limit, weight, value. - Tags, icon/sprite reference. - Allowed storage
categories. - Optional durability, quality, perishability.

Inventory, carried items và storage phải có transaction rõ ràng. Khi
chuyển đồ, trừ nguồn và cộng đích trong cùng một thao tác logic. Không
cho phép số lượng âm hoặc tạo vật phẩm ngoài ý muốn.

Storage: - Filter theo item/category/tag. - Priority. - Capacity. -
Access rules. - Haul destination. - Full/blocked state.

Crafting: - Recipe input/output. - Work time. - Required station, skill,
technology. - Queue mode: fixed count, repeat, maintain stock. - Reserve
input materials trước khi bắt đầu.

## 9. Construction, room và zone

### 9.1. Building definition

-   ID, footprint, placement rules.
-   Cost, work amount, hit points.
-   Required technology.
-   Buildable terrain and obstruction rules.
-   Function/capabilities.
-   Visual assets and orientation.

### 9.2. Blueprint lifecycle

`Preview -> Validated -> Placed -> WaitingForMaterials -> UnderConstruction -> Completed`
Nhánh lỗi: `Blocked`, `Cancelled`, `Destroyed`.

Blueprint phải lưu chi phí, vật liệu đã giao, vật liệu còn thiếu và
progress. Công nhân phải vận chuyển vật liệu, sau đó mới tăng
construction progress theo luật đã định.

### 9.3. Room

Room được nhận diện từ tường/cửa và tính chất bao kín. Room có diện
tích, temperature, cleanliness, beauty, floor, contents và room type.
Thuật toán room detection cần có kiểm thử cho cửa mở/đóng, vùng hở,
tường bị phá và bản đồ biên.

### 9.4. Zone

Zone là quy tắc cho vùng, không phải building: - Growing zone. -
Stockpile zone. - Allowed area. - Restricted area. - Animal pen hoặc
work area khi hỗ trợ.

## 10. Colony simulation

### 10.1. Pawn profile

Pawn có ID, tên, tuổi, traits, skills, needs, mood, health, inventory,
equipment, social relations, current job và schedule.

### 10.2. Needs/Mood

Mỗi need có value, decay/recovery rate, thresholds và source of
recovery. Mood tổng hợp ảnh hưởng từ needs, environment, room, social
relations và events. Không hard-code từng trait vào nhiều hệ thống; dùng
modifier definitions.

### 10.3. Skills/Traits

Skill ảnh hưởng năng suất và có tiến trình tăng trưởng. Trait phải có
hiệu ứng gameplay cụ thể, cấu hình được, có giới hạn cộng dồn và hiển
thị được trong UI.

### 10.4. Health

Health hỗ trợ conditions, injuries, illnesses, treatment state và
medical supplies. Mức chi tiết giải phẫu chỉ triển khai khi gameplay
cần. Mọi condition phải có duration, severity, effect và treatment
rules.

### 10.5. Schedule

Schedule chia ngày thành các khung hoạt động như work, sleep, recreation
và unrestricted. Job priority vẫn quyết định trong phạm vi lịch và quy
tắc khẩn cấp.

## 11. Farming và animals

Plant definition: - Growth stages. - Growth duration. -
Temperature/light/water/fertility requirements. - Yield and harvest
rules. - Seasonal restrictions.

Animal definition: - Species, age, health, needs. - Diet, movement,
habitat. - Tame/breed/produce rules. - Ownership and allowed area.

Farming jobs gồm prepare soil, sow, tend, harvest. Animal jobs gồm feed,
tame, breed, milk/shear/collect nếu loài hỗ trợ, rescue và transport.

## 12. Technology và progression

Technology definition gồm ID, cost, research time, prerequisites,
required station/skill và effects. Effect phải được áp dụng thực tế vào
hệ thống liên quan. Technology tree phải kiểm tra dependency cycle,
missing prerequisite và duplicate ID.

## 13. Military và combat

Dùng chung nền tảng Entity/Unit nhưng phân biệt role/capability. Hỗ
trợ: - Unit roles: infantry, ranged, cavalry, support, special. - Group
selection and control. - Move, stop, attack, hold, follow, patrol,
guard. - Formation slots. - Target selection and attack range. -
Projectile or melee resolution. - Terrain, obstruction, cover and line
of sight. - Building defenses, walls and gates. - Death/defeat cleanup
and inventory drop rules.

Không để combat AI ghi đè lệnh người chơi mà không có quy tắc rõ ràng.
Dùng cùng damage/health rules cho player và opponent khi phù hợp.

## 14. Faction, settlement và diplomacy

Faction có ID, territory, population, resources, settlements, relations,
behavior profile và activity state. Quan hệ có thể là allied, neutral,
hostile hoặc trạng thái mở rộng. Trading, quests, access và conflict
phải kiểm tra relation rules. Factions cần simulation ở mức phù hợp,
không bắt buộc mô phỏng từng pawn ở khu vực xa nếu không cần.

## 15. Weather, events và storyteller

Weather chịu ảnh hưởng bởi biome/season và tác động đến farming,
movement, health và production. Event definition gồm trigger conditions,
cooldown, weight, target scope, effects, notification và resolution.
Storyteller điều phối nhịp sự kiện, kiểm tra khả năng xử lý của thuộc
địa và tránh tạo chuỗi sự kiện bất khả thi.

## 16. UI và UX

UI đọc dữ liệu từ simulation và gửi command, không sở hữu dữ liệu
gameplay chính. Mọi panel phải phản ánh state thật. Notification cần
điều hướng camera đến entity/position nếu target còn tồn tại. Minimap và
overlays phải dùng cùng dữ liệu map/visibility với gameplay.

## 17. Save/Load

Save phải gồm: - Save version and game version. - World seed, map
parameters and map state. - Entity/Prop/Building states. - Inventory,
storage and item stacks. - Jobs, reservations and production queues. -
Needs, skills, mood, health, schedules. - Technology, factions,
diplomacy and settlements. - Weather, events, simulation clock and RNG
state khi cần tái lập.

Load phải theo thứ tự: đọc metadata, migrate schema, tạo world/map, tạo
definitions references, khôi phục entities, khôi phục
relationships/jobs, validate, rồi mới chạy simulation. Không lưu object
reference trực tiếp nếu định dạng không hỗ trợ ổn định.

## 18. Performance

-   Đo trước khi tối ưu.
-   Dùng spatial index/chunk lookup khi có lợi.
-   Cache kết quả terrain/path queries có invalidation rõ ràng.
-   Giới hạn số path requests mỗi tick.
-   Không chạy pathfinding toàn bản đồ cho mọi unit mỗi frame.
-   Dùng update frequency theo mức độ quan trọng.
-   Mô phỏng xa camera ở mức đơn giản chỉ khi kết quả gameplay vẫn nhất
    quán.
-   Tránh tạo object/list tạm quá nhiều trong hot loops.
-   Theo dõi FPS, tick duration, active entities, path requests, job
    scan time và memory.

## 19. Error handling, logging và debugging

Log cần có mức DEBUG/INFO/WARNING/ERROR. Mỗi lỗi job nên có reason code
để tránh lặp lại cùng lỗi không rõ nguyên nhân. Debug tools nên cho phép
xem: - Grid coordinates and terrain cost. - Entity occupancy. - Path and
destination. - Current job and reservation owner. - Inventory
transfers. - Building placement validation reason. - Simulation tick
timing.

Không để debug overlay ảnh hưởng luật gameplay.

## 20. Testing strategy

-   Unit tests: cost, recipe, reservation, job scoring, resource
    transfer, save schema.
-   Integration tests: gather-to-storage, blueprint-to-building,
    farm-to-harvest, recruit-to-command, trade transaction.
-   Deterministic tests: same seed, same inputs, same simulation steps.
-   Regression tests: các tính năng đã hoạt động trước thay đổi.
-   Gameplay acceptance tests: vòng chơi tổng hợp từ nhóm cư dân nhỏ đến
    sản xuất và phòng thủ.

## 21. Quy trình cập nhật tài liệu

Khi kiến trúc thay đổi: 1. Cập nhật source code. 2. Chạy tests. 3. Cập
nhật ARCHITECTURE.md nếu trách nhiệm hoặc dependency thay đổi. 4. Cập
nhật FEATURES.md theo bằng chứng. 5. Cập nhật plan.md và ghi lý do thay
đổi. 6. Không sửa trạng thái tài liệu để che lỗi hoặc tính năng chưa
hoàn thành.
