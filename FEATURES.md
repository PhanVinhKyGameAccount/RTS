# FEATURES.md

# Danh mục tính năng và tiêu chí nghiệm thu

> Tài liệu này mô tả phạm vi game và trạng thái đã biết. Các trạng thái
> ban đầu là tạm thời dựa trên lần rà soát trước và phải được AI Agent
> xác minh bằng source code, test và gameplay.

## 1. Quy ước trạng thái

-   DONE: Có implementation, chạy được và đã kiểm thử theo tiêu chí.
-   PARTIAL: Có một phần hoạt động, còn thiếu trường hợp hoặc tính năng.
-   PLANNED: Yêu cầu trong thiết kế, chưa có bằng chứng implementation.
-   UNKNOWN: Chưa đủ dữ liệu để kết luận. Agent phải kiểm tra.
-   BLOCKED: Chưa thể làm do thiếu dependency hoặc quyết định.

Không chuyển sang DONE chỉ vì tìm thấy class, file, menu hoặc
placeholder. Cần kiểm tra luồng gameplay thực tế.

## 2. Tổng quan dự án

Game chiến thuật thời gian thực kết hợp mô phỏng thuộc địa. Mục tiêu
cuối là một thế giới có cư dân tự sinh hoạt, làm việc, sản xuất, giao
tiếp và phản ứng với môi trường; người chơi quản lý thuộc địa, kinh tế,
công trình, công nghệ và quân đội; các phe phái và khu định cư tạo ra
hoạt động ở cấp thế giới.

## 3. Bảng trạng thái tổng quan ban đầu

  ----------------------------------------------------------------------------------------
  ID                Hệ thống                   Trạng thái ban    Ghi chú
                                               đầu               
  ----------------- -------------------------- ----------------- -------------------------
  MAP-01            Grid map 2D                PARTIAL           Đã ghi nhận

  MAP-02            Terrain cơ bản             PARTIAL           Soil/grass/sand/water đã
                                                                 ghi nhận

  MAP-03            Seeded map generation      PARTIAL           Có river/lake generation

  MAP-04            Biome system               PLANNED           Chưa có bằng chứng

  MAP-05            World Map / Local Map      PLANNED           Chưa có bằng chứng

  MAP-06            Chunk streaming            UNKNOWN           Cần kiểm tra

  PROP-01           Trees/rocks/resource nodes PARTIAL           Đã ghi nhận

  PROP-02           Prop definitions and       UNKNOWN           Cần kiểm tra
                    lifecycle                                    

  UNIT-01           Unit/entity base           PARTIAL           Đã ghi nhận

  UNIT-02           Pawn personal profile      PLANNED           Chưa có bằng chứng

  UNIT-03           Needs, mood, health        PLANNED           Chưa có bằng chứng

  UNIT-04           Skills and traits          PLANNED           Chưa có bằng chứng

  MOVE-01           Weighted A\*               PARTIAL           Đã ghi nhận

  MOVE-02           Group movement/formations  PARTIAL           Đã ghi nhận

  JOB-01            Unified job system         PLANNED           Cần xác minh kỹ

  JOB-02            Work priorities            PLANNED           Chưa có bằng chứng

  JOB-03            Reservation system         PLANNED           Chưa có bằng chứng

  ECO-01            Wood/stone gathering       PARTIAL           Đã ghi nhận

  ECO-02            Inventory/items            PLANNED           Chưa có bằng chứng

  ECO-03            Storage/hauling            PLANNED           Chưa có bằng chứng

  ECO-04            Crafting/production        PARTIAL           Training queue có,
                                                                 crafting chưa rõ

  BUILD-01          Building                   PARTIAL           Buildings/HP đã ghi nhận
                    placement/buildings                          

  BUILD-02          Blueprint/construction     UNKNOWN           Cần kiểm tra
                    workflow                                     

  BUILD-03          Rooms/zones                PLANNED           Chưa có bằng chứng

  FARM-01           Farming                    PLANNED           Chưa có bằng chứng

  ANIM-01           Animal simulation          PLANNED           Chưa có bằng chứng

  TECH-01           Technology tree            PLANNED           Chưa có bằng chứng

  MIL-01            Unit selection/commands    PARTIAL           Đã ghi nhận

  MIL-02            Melee/ranged combat        PARTIAL           Đã ghi nhận

  MIL-03            Military roles/training    PARTIAL           Villager/soldier/archer
                                                                 và queue

  MIL-04            Walls/gates/defenses       UNKNOWN           Cần kiểm tra

  AI-01             Basic opponent AI          PARTIAL           Đã ghi nhận

  AI-02             Autonomous colony AI       PLANNED           Chưa có bằng chứng

  FAC-01            Factions/diplomacy/trade   PLANNED           Chưa có bằng chứng

  EVT-01            Events/storyteller         PLANNED           Chưa có bằng chứng

  ENV-01            Weather/seasons            PLANNED           Chưa có bằng chứng

  UI-01             Camera/minimap/debug tools PARTIAL           Đã ghi nhận

  UI-02             Pawn/building/item         UNKNOWN           Cần kiểm tra
                    management UI                                

  SAVE-01           Full save/load             UNKNOWN           Cần kiểm tra

  PERF-01           Fixed-step simulation      PARTIAL           Đã ghi nhận

  PERF-02           Event Bus/System Scheduler PARTIAL           Đã ghi nhận

  PERF-03           Profiling/performance      UNKNOWN           Cần kiểm tra
                    budgets                                      

  TEST-01           Automated tests            UNKNOWN           Cần kiểm tra
  ----------------------------------------------------------------------------------------

## 4. Đặc tả tính năng chi tiết

### 4.1. World, Map và Terrain

#### MAP-01 Grid map

Mục tiêu: - Map chia thành cell có tọa độ ổn định. - Các hệ thống truy
vấn cell nhất quán. - Screen position, world position và grid coordinate
chuyển đổi chính xác.

Yêu cầu: - Cell tồn tại trong bounds. - Hỗ trợ truy vấn terrain,
occupancy, walkability và buildability. - Không để camera offset làm sai
cell được click. - Cell data không chứa logic giao diện.

Nghiệm thu: - Click cell ở các vị trí khác nhau cho đúng tọa độ. -
Camera di chuyển/zoom không làm sai lựa chọn. - Entity/building chiếm
nhiều ô được truy vấn đúng.

#### MAP-02 Terrain

Loại mục tiêu: đồng bằng, cỏ, đất, cát, đồi, núi, rừng, sông, hồ, biển,
đầm lầy, sa mạc và tuyết. Mỗi terrain definition có movement cost,
buildability, fertility, moisture, elevation rules và visual reference
phù hợp. Nghiệm thu: pathfinding và placement dùng cùng một quy tắc
terrain; terrain mới có thể thêm bằng data definition nếu không cần
thuật toán đặc biệt.

#### MAP-03 Map generation

-   Seed xác định kết quả.
-   Generation có các bước height/landform, water, biome, terrain,
    props/resources, spawn points và validation.
-   Lưu seed và generation parameters. Nghiệm thu: cùng seed/version cho
    kết quả lặp lại; map không tạo điểm bắt đầu không thể thoát hoặc
    thiếu tài nguyên bắt buộc theo luật mode.

#### MAP-04 Biome

Biome quyết định khí hậu, terrain distribution, cây, động vật, nước và
tài nguyên. Nghiệm thu: hai biome khác nhau tạo phân bố môi trường khác
nhau và ảnh hưởng gameplay, không chỉ thay đổi màu nền.

#### MAP-05 World Map / Local Map

World Map gồm region, biome, ownership, settlements, resources, factions
và exploration. Local Map là vùng chơi chi tiết. Chuyển cấp bản đồ phải
giữ liên kết dữ liệu và trạng thái khu vực.

#### MAP-06 Chunk

Chunk quản lý vùng map, entity, visibility, save/load và active
simulation. Chỉ đánh dấu DONE khi unload/reload không làm mất job,
inventory, health, building progress hoặc event state.

### 4.2. Props và tài nguyên môi trường

#### PROP-01 Natural/resource props

-   Cây, bụi, đá, mỏ và tàn tích có ID/definition.
-   Phân biệt prop trang trí với prop khai thác.
-   Prop có trạng thái visual tương ứng: growing, mature, damaged,
    depleted, destroyed.
-   Resource node có quantity và yield rules.

Nghiệm thu: - Khai thác làm giảm đúng lượng tài nguyên. - Khi cạn, node
chuyển trạng thái đúng. - Prop trang trí không tạo job khai thác. -
Không tạo hai resource node trùng trên cùng vị trí không hợp lệ.

#### PROP-02 Prop definitions

Definition chứa category, footprint, sprite references, blocking rules,
resource capability và lifecycle. Thêm loại prop mới không đòi hỏi copy
toàn bộ logic cũ.

### 4.3. Pawn, Unit và Colony simulation

#### UNIT-01 Entity/Unit foundation

-   ID, team/faction, position, footprint, health/state và role.
-   Hỗ trợ unit selection, command và simulation.
-   Pawn và military unit chia sẻ nền tảng phù hợp.

#### UNIT-02 Personal profile

-   Tên, tuổi, traits, skills, health, needs, mood, inventory,
    equipment, relations, schedule và current job.
-   UI hiển thị dữ liệu thực.
-   Tên/ID ổn định qua save/load.

#### UNIT-03 Needs

Tối thiểu: food, rest, recreation, social, comfort và living conditions.
Mỗi need có current value, decay/recovery, thresholds, urgency và ways
to satisfy. Nghiệm thu: need thay đổi theo simulation time, ảnh hưởng
job choice/performance, được lưu và phục hồi.

#### UNIT-04 Mood

Mood nhận modifier từ needs, room, environment, social relations và
events. Trait hoặc mood effect phải có nguồn, thời gian và giới hạn cộng
dồn. Mood ảnh hưởng hành vi hoặc hiệu suất theo luật cân bằng.

#### UNIT-05 Health

Hỗ trợ conditions, illness, injury, treatment, medical supplies và
doctor jobs. Chưa cần mô phỏng giải phẫu chi tiết nếu chưa được duyệt.
Không để condition tồn tại vô hạn khi duration đã hết.

#### UNIT-06 Skills

Nhóm lao động: construction, mining, farming, cooking, crafting,
hauling. Nhóm chuyên môn: medical, research, social, art. Nhóm chiến
đấu: melee, ranged và kỹ năng quân sự. Skill level ảnh hưởng hiệu suất
và tăng qua hoạt động có giới hạn.

#### UNIT-07 Traits

Trait phải có effect gameplay có thể cấu hình. Cần định nghĩa modifier,
stacking rule, eligibility và UI description. Không tạo trait chỉ có
tên/mô tả nhưng không có hiệu ứng.

#### UNIT-08 Schedule

Lịch theo khung work/sleep/recreation/unrestricted. Lịch ảnh hưởng job
availability nhưng phải có emergency override đã định nghĩa.

### 4.4. AI, Job và Work Priority

#### JOB-01 Unified Job System

Job types: gather, build, sow, tend, harvest, cook, craft, haul, repair,
research, treat, rescue, feed, tame và các job mở rộng. Job lifecycle:
created, available, reserved, in progress, completed, cancelled, failed,
blocked, expired. Mỗi job cần target, requirements, priority, progress,
failure reason và reservation policy.

#### JOB-02 Work priority

-   Mỗi pawn có thể bật/tắt loại công việc.
-   Priority từ 1 đến 4, 1 là cao nhất.
-   Tie-break có thể xét urgency, distance, skill, wait time.
-   Direct order ưu tiên hơn automatic job theo luật rõ ràng. Nghiệm
    thu: đổi priority làm thay đổi job selection có thể quan sát và kiểm
    thử.

#### JOB-03 Reservation

-   Mục tiêu độc quyền không được nhiều pawn reserve đồng thời.
-   Job có thể làm theo nhóm khai báo capacity.
-   Reservation giải phóng khi complete/cancel/fail/death/unload.
-   Có timeout/recovery nếu worker bị mất hoặc target bị xóa. Nghiệm
    thu: không còn worker giữ mục tiêu vĩnh viễn hoặc nhiều worker cùng
    lấy một lượng item không đủ.

#### JOB-04 Failure recovery

Khi path bị chặn, resource cạn, tool thiếu, storage đầy, pawn mệt hoặc
target biến mất, job phải ghi reason, release reservation và
retry/reassign theo policy. Tránh retry mỗi tick gây tải CPU.

### 4.5. Movement và Pathfinding

#### MOVE-01 Pathfinding

-   Grid traversal có walkability và weighted terrain cost.
-   A\* hoặc thuật toán phù hợp với map hiện tại.
-   Building, wall, water và props có blocking rule.
-   Path được invalidate khi map thay đổi. Nghiệm thu: không đi xuyên
    vật cản, không đi ra ngoài map, xử lý target unreachable.

#### MOVE-02 Group movement

-   Chọn nhiều unit và tạo destination slots.
-   Hỗ trợ formation như line/column/box hoặc kiểu hiện có.
-   Tránh xếp chồng, giảm va chạm và xử lý slot bị block. Nghiệm thu:
    nhóm di chuyển đến khu vực hợp lệ, không tập trung tất cả vào một
    cell.

#### MOVE-03 Path performance

-   Hạn chế path request mỗi tick.
-   Cache chỉ dùng khi có invalidation đúng.
-   Có debug overlay cho path và lý do fail. Nghiệm thu bằng stress test
    nhiều unit.

### 4.6. Economy, Items, Inventory và Storage

#### ECO-01 Resource definitions

Nhóm thực phẩm, nguyên liệu tự nhiên, khoáng sản, nguyên liệu công
nghiệp và hàng tiêu dùng. Mỗi loại có ID, category, weight, value, stack
limit, tags và optional properties.

#### ECO-02 Resource gathering

-   Job kiểm tra node, tool, skill, reachability và allowed area.
-   Resource node giảm quantity.
-   Tạo item stack tương ứng.
-   Item phải được mang hoặc chuyển đến storage. Nghiệm thu: tổng lượng
    item được tạo không vượt lượng node đã khai thác theo recipe/yield
    rules.

#### ECO-03 Inventory

Pawn có inventory/equipment. Hỗ trợ stack, capacity/weight, transfer,
equip/unequip và validation. Không mất item khi pawn bị hủy hoặc chuyển
trạng thái.

#### ECO-04 Storage

-   Nhiều kho với filter, priority, capacity và access rules.
-   Hauler tìm kho phù hợp.
-   Khi kho đầy, chọn kho khác hoặc giữ hàng ở vị trí an toàn.
-   Hỗ trợ stockpile zones. Nghiệm thu: item không biến mất, không vượt
    capacity, không vận chuyển vào kho bị cấm.

#### ECO-05 Hauling

-   Job reserve item stack và destination capacity.
-   Worker lấy item, vận chuyển và cập nhật số lượng.
-   Nếu destination mất hoặc đầy, tìm phương án xử lý.
-   Không duplicate item khi job bị cancel giữa chừng.

#### ECO-06 Crafting/Production

Recipe có input, output, work time, station, skill, technology và queue.
Hỗ trợ fixed count, repeat và maintain stock. Reserve nguyên liệu trước
khi bắt đầu. Nghiệm thu: input/output chính xác, không sản xuất nếu
thiếu điều kiện.

#### ECO-07 Market/Trading

Market có stock, buy/sell price, supply/demand modifiers và transaction
log. Trading phải thay đổi inventory/resources hai phía đồng bộ. Faction
relation có thể giới hạn giao dịch.

### 4.7. Building, Construction, Room và Zone

#### BUILD-01 Building definitions

Mỗi building có ID, footprint, cost, build time, HP, placement rules,
unlock requirements, function/capabilities và visual assets.

#### BUILD-02 Placement preview

-   Preview hiển thị footprint.
-   Valid/invalid state có lý do cụ thể.
-   Kiểm tra terrain, occupancy, resources, allowed area và access.
-   Confirm tạo blueprint, không tự biến thành building hoàn chỉnh.

#### BUILD-03 Blueprint/construction

-   Blueprint chờ vật liệu.
-   Worker haul materials.
-   Construction progress tăng theo skill/work speed.
-   Thiếu vật liệu thì pause.
-   Hoàn thành thì tạo building state đúng.
-   Hủy/phá hủy xử lý vật liệu theo rule. Nghiệm thu: không hoàn thành
    khi thiếu vật liệu hoặc chưa đủ progress.

#### BUILD-04 Room

Room detection dựa trên enclosure/tường/cửa. Room có area, temperature,
cleanliness, beauty, floor và contents. Tường/cửa thay đổi phải cập nhật
room đúng.

#### BUILD-05 Zones

Growing, stockpile, allowed/restricted areas và animal zones. Zone là
vùng luật, không phải building. Pawn phải tuân thủ allowed area khi chọn
job và path.

### 4.8. Farming và Animals

#### FARM-01 Plant growth

Cây trồng có stages, growth time, soil/fertility, water,
temperature/light needs, yield và harvest state. \#### FARM-02 Farming
jobs Prepare, sow, tend, harvest. Cần seed/material, skill và zone hợp
lệ. \#### ANIM-01 Animal entities Species, age, health, needs, diet,
habitat, movement, ownership, taming/breeding. \#### ANIM-02 Animal jobs
Feed, tame, care, transport, collect products và rescue khi có hỗ trợ.
Nghiệm thu: cây/động vật thay đổi theo simulation time và không bỏ qua
environmental requirements.

### 4.9. Technology và progression

#### TECH-01 Technology definitions

ID, branch, cost, research time, prerequisites, required station/skill
và effects. \#### TECH-02 Technology tree Nhiều nhánh: economy,
agriculture, construction, military, science. Kiểm tra dependency và
cycle. \#### TECH-03 Effects Nghiên cứu phải thay đổi luật gameplay thực
tế, ví dụ yield, work speed, building unlock, item unlock hoặc combat
capability. Không chấp nhận unlock chỉ thay UI label.

### 4.10. Military và Combat

#### MIL-01 Recruitment/training

-   Villager, soldier, archer đã được ghi nhận.
-   Mở rộng infantry, cavalry, support và special units theo data
    definition.
-   Building, cost, queue time và population/capacity rules. \####
    MIL-02 Orders/groups Move, stop, attack, hold, follow, patrol,
    guard, group hotkeys và formations. \#### MIL-03 Combat
-   Target validation, range, cooldown, damage, armor/defense,
    projectile/melee.
-   Health/death state và cleanup.
-   Line of sight/obstruction khi hệ thống hỗ trợ.
-   Terrain/cover modifiers khi được thiết kế. \#### MIL-04 Base defense
    Walls, gates, defensive structures và repair. Kiểm tra pathing,
    placement, attack interaction và gate access. \#### MIL-05
    Defeat/drop rules Khi unit bị loại, xử lý inventory/equipment theo
    rule cấu hình. Không để item duplicate hoặc biến mất ngoài ý muốn.

### 4.11. Opponent AI, Faction và Diplomacy

#### AI-01 Opponent AI

Đã ghi nhận AI cơ bản có posture/target/training behavior. Cần kiểm thử
develop/defend/attack, resource constraints, target validity và unit
cap.

#### AI-02 Colony AI

Pawn tự chọn job theo priority, skill, needs, schedule, distance,
allowed area và reservation. Đây là hệ thống lớn, không coi opponent AI
là bằng chứng colony AI đã có.

#### FAC-01 Factions

Faction có ID, territory, population, resources, settlements, relation
map và behavior profile. \#### FAC-02 Diplomacy Allied/neutral/hostile,
trade, access, quests, relation changes và event consequences. \####
FAC-03 Settlement simulation Settlement có size, population, resources,
buildings, owner/controller và activity. Faction phải có hoạt động độc
lập ở mức simulation đã định.

### 4.12. Weather, Events và Storyteller

#### ENV-01 Weather

Rain, sunny, snow, fog và các điều kiện môi trường. Weather có
duration/intensity và ảnh hưởng đến movement, farming, health hoặc
outdoor work. \#### ENV-02 Seasons Seasonal cycle ảnh hưởng temperature,
rainfall, crops, animals và resource availability. \#### EVT-01 Events
Event có trigger, cooldown, weight, target, effects, notification và
resolution. \#### EVT-02 Storyteller Theo dõi colony state, threat,
economy và recovery time. Điều phối sự kiện theo profile; không tạo
event bất khả thi hoặc chồng quá mức.

### 4.13. UI, Save/Load và Performance

#### UI-01 Main HUD

Resource bar, clock, pause/speed, alerts, menu. \#### UI-02 Context
panels Pawn, building, item, resource, group, job và technology panels
hiển thị state thật. \#### UI-03 Notifications Có category, severity,
target và camera navigation. \#### UI-04 Minimap/overlays Terrain,
buildings, units, explored area, resources, zones và debug overlays.
\#### SAVE-01 Save/load Lưu toàn bộ world simulation state, không chỉ vị
trí và hình ảnh. Có schema version và migration. \#### PERF-01
Simulation scheduling Tách render và simulation; update cadence theo hệ
thống. \#### PERF-02 Scaling Stress test nhiều pawn, props, buildings,
path requests và events. \#### TEST-01 Automated/gameplay tests Có unit,
integration, deterministic, regression và full-loop tests.

## 5. Gameplay acceptance scenarios

### Scenario A: Vòng lặp thuộc địa cơ bản

1.  Bắt đầu với nhóm cư dân nhỏ và tài nguyên ban đầu.
2.  Chọn cây/đá và giao lệnh khai thác.
3.  Worker tìm đường, khai thác và tạo item.
4.  Hauler đưa item vào kho hợp lệ.
5.  Người chơi đặt blueprint nhà.
6.  Worker lấy vật liệu và xây dựng.
7.  Pawn có nơi nghỉ và nhu cầu được đáp ứng.
8.  Lưu game, thoát và load lại. Kết quả: item, pawn, building progress,
    job và simulation clock giữ đúng trạng thái.

### Scenario B: Tự động hóa lao động

1.  Bật work types cho từng pawn.
2.  Đặt priority khác nhau.
3.  Tạo nhiều job cùng lúc.
4.  Hai pawn cùng hướng đến một resource.
5.  Reservation ngăn xung đột.
6.  Target bị khai thác hết hoặc path bị chặn. Kết quả: AI giải phóng
    reservation, ghi failure reason và chọn job hợp lệ khác.

### Scenario C: Kinh tế và sản xuất

1.  Thu thập nguyên liệu.
2.  Chuyển vào storage.
3.  Đặt recipe và production queue.
4.  Reserve nguyên liệu.
5.  Sản xuất output.
6.  Duy trì stock threshold. Kết quả: input/output và inventory
    transaction chính xác.

### Scenario D: Quân sự

1.  Tuyển unit từ building phù hợp.
2.  Chọn một unit và group.
3.  Ra lệnh move/attack/patrol.
4.  Kiểm tra formation và path.
5.  Giao chiến với opponent.
6.  Xử lý defeat và item drops. Kết quả: không có unit đi xuyên vật cản,
    target invalid hoặc item duplication.

### Scenario E: World simulation

1.  Tạo world bằng seed.
2.  Tạo biome và settlements.
3.  Factions có relation và economy.
4.  Weather và event tác động đến colony.
5.  Người chơi giao thương hoặc thay đổi relation. Kết quả: sự kiện có
    điều kiện hợp lệ, tác động gameplay và được save/load.

## 6. Quy tắc cập nhật trạng thái

Mỗi lần sửa: - Ghi file/module liên quan. - Ghi test đã chạy và kết
quả. - Ghi lỗi còn lại. - Cập nhật trạng thái đúng bằng chứng. - Không
tự đánh dấu DONE theo cảm tính.
