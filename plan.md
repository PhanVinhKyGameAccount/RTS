# plan.md

# Roadmap triển khai, thứ tự phụ thuộc và tiến độ

> Đây là roadmap mục tiêu cho dự án. Trước khi code, AI Agent phải audit
> repository và thay các giả định bằng thông tin thực tế. Không được xóa
> hoặc viết lại hệ thống đang hoạt động chỉ để khớp roadmap.

## 1. Quy tắc quản lý tiến độ

### 1.1. Trạng thái

-   TODO: Chưa bắt đầu.
-   IN PROGRESS: Đang triển khai.
-   TESTING: Code đã viết, đang kiểm thử.
-   DONE: Tiêu chí nghiệm thu đã đạt và có bằng chứng.
-   BLOCKED: Bị chặn bởi dependency, lỗi hoặc quyết định chưa có.

### 1.2. Definition of Ready

Một task sẵn sàng bắt đầu khi: - Mục tiêu rõ ràng. - Dependency đã hoàn
thành. - File/module liên quan đã được xác định. - Acceptance criteria
có thể kiểm tra. - Có cách bảo vệ tính năng cũ.

### 1.3. Definition of Done

Một task chỉ DONE khi: - Implementation chạy được trong game. - Không có
placeholder thay cho logic cần thiết. - Test liên quan đã chạy. -
Regression checks đã chạy. - Không phát sinh lỗi nghiêm trọng mới. - Tài
liệu liên quan đã cập nhật. - Có ghi rõ file thay đổi và kết quả kiểm
thử.

### 1.4. Quy tắc làm việc của Agent

1.  Trước mỗi phase, đọc source liên quan và kiểm tra trạng thái thực
    tế.
2.  Chia phase thành task nhỏ, mỗi task có đầu ra kiểm chứng được.
3.  Chỉ làm một nhóm thay đổi liên quan tại một thời điểm.
4.  Không tạo nhiều module chưa kết nối.
5.  Sau mỗi task, chạy test phù hợp.
6.  Khi test fail, dừng mở rộng phạm vi và sửa nguyên nhân.
7.  Nếu phát hiện kiến trúc khác tài liệu, cập nhật đề xuất trước khi
    refactor.
8.  Không tự ý đổi engine, framework, dependency lớn hoặc save schema.
9.  Không xóa file/asset/save/config nếu chưa có phê duyệt.
10. Cập nhật trạng thái và nhật ký ngay sau mỗi task.

## 2. Phase 0: Repository audit và baseline

Mục tiêu: hiểu chính xác dự án trước khi sửa.

  --------------------------------------------------------------------------
  ID             Công việc      Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------- -------------- -------------- --------------
  P0-01          Liệt kê toàn   None           P0             TODO
                 bộ thư mục,                                  
                 source,                                      
                 assets, tests,                               
                 configs                                      

  P0-02          Xác định entry P0-01          P0             TODO
                 point, cách                                  
                 chạy game và                                 
                 dependency                                   

  P0-03          Đọc module     P0-01          P0             TODO
                 graph và xác                                 
                 định trách                                   
                 nhiệm file                                   

  P0-04          Chạy game ở    P0-02          P0             TODO
                 trạng thái                                   
                 hiện tại, ghi                                
                 lỗi baseline                                 

  P0-05          Chạy test hiện P0-02          P0             TODO
                 có và lưu kết                                
                 quả                                          

  P0-06          Đối chiếu      P0-03          P0             TODO
                 source với                                   
                 FEATURES.md và                               
                 note.txt                                     

  P0-07          Ghi module     P0-03          P1             TODO
                 trùng lặp,                                   
                 coupling, TODO                               
                 và rủi ro                                    

  P0-08          Cập nhật kiến  P0-04..07      P0             TODO
                 trúc thực tế                                 
                 và đề xuất                                   
                 thay đổi                                     
  --------------------------------------------------------------------------

Đầu ra bắt buộc: - Repository inventory. - Current architecture map. -
Baseline run/test report. - Feature status đã xác minh. - Danh sách
blocker và đề xuất ưu tiên.

Không bắt đầu triển khai feature mới trước khi có baseline, trừ khi
người dùng yêu cầu rõ.

## 3. Phase 1: Nền tảng World, Grid, Tile, Terrain và Camera

Mục tiêu: ổn định nền tảng map và tọa độ.

  ---------------------------------------------------------------------------
  ID             Công việc       Phụ thuộc      Ưu tiên        Trạng thái
  -------------- --------------- -------------- -------------- --------------
  P1-01          Xác minh cell   P0             P0             TODO
                 coordinate,                                   
                 world                                         
                 coordinate,                                   
                 screen                                        
                 coordinate                                    

  P1-02          Chuẩn hóa truy  P1-01          P0             TODO
                 vấn bounds,                                   
                 occupancy,                                    
                 walkability                                   

  P1-03          Chuẩn hóa       P1-02          P0             TODO
                 Terrain                                       
                 definitions và                                
                 movement cost                                 

  P1-04          Kiểm tra camera P1-01          P0             TODO
                 pan/zoom và                                   
                 mouse-to-cell                                 
                 conversion                                    

  P1-05          Chuẩn hóa map   P0             P1             TODO
                 seed và                                       
                 generation                                    
                 parameters                                    

  P1-06          Kiểm tra        P1-05          P1             TODO
                 river/lake                                    
                 generation và                                 
                 map validation                                

  P1-07          Tạo test        P1-05..06      P1             TODO
                 deterministic                                 
                 cho map                                       
                 generation                                    

  P1-08          Kiểm tra        P1-01..04      P2             TODO
                 minimap, map                                  
                 editor và debug                               
                 overlays                                      
  ---------------------------------------------------------------------------

Nghiệm thu: - Tọa độ không lệch khi camera di chuyển. - Cell ngoài
bounds được xử lý an toàn. - Terrain cost nhất quán giữa pathfinding và
UI. - Cùng seed/version tái tạo kết quả như quy định. - Map bắt đầu hợp
lệ.

## 4. Phase 2: Prop, Entity, Resource và dữ liệu định nghĩa

Mục tiêu: chuẩn hóa vật thể và dữ liệu môi trường.

  -----------------------------------------------------------------------------------
  ID             Công việc               Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ----------------------- -------------- -------------- --------------
  P2-01          Audit Entity, Prop,     P1             P0             TODO
                 ResourceNode và                                       
                 occupancy hiện tại                                    

  P2-02          Xác định ID và          P2-01          P0             TODO
                 lifecycle cho runtime                                 
                 objects                                               

  P2-03          Phân biệt Tile, Prop,   P2-01          P0             TODO
                 Entity bằng API rõ ràng                               

  P2-04          Chuẩn hóa resource      P2-02          P1             TODO
                 definitions và quantity                               
                 rules                                                 

  P2-05          Chuẩn hóa prop visual   P2-03..04      P1             TODO
                 states và                                             
                 destruction/depletion                                 

  P2-06          Thêm validation cho     P2-02          P1             TODO
                 duplicate ID và invalid                               
                 placement                                             

  P2-07          Test spawn, remove,     P2-04..06      P1             TODO
                 depletion và state                                    
                 transitions                                           
  -----------------------------------------------------------------------------------

Nghiệm thu: - Không tạo resource node trùng. - Khai thác làm giảm đúng
resource quantity. - Prop trang trí không bị xử lý như resource. - Xóa
entity cập nhật occupancy và references.

## 5. Phase 3: Unit, Movement, Pathfinding, Selection và Commands

Mục tiêu: có nền tảng điều khiển đơn vị ổn định cho worker và quân đội.

  --------------------------------------------------------------------------
  ID             Công việc      Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------- -------------- -------------- --------------
  P3-01          Audit          P2             P0             TODO
                 Entity/Unit                                  
                 data và                                      
                 command flow                                 

  P3-02          Chuẩn hóa      P3-01          P0             TODO
                 movement state                               
                 và destination                               

  P3-03          Kiểm thử       P3-02          P0             TODO
                 weighted A\*                                 
                 với terrain và                               
                 blockers                                     

  P3-04          Path           P3-03          P1             TODO
                 invalidation                                 
                 khi                                          
                 map/building                                 
                 thay đổi                                     

  P3-05          Kiểm thử       P3-01          P1             TODO
                 selection đơn                                
                 và selection                                 
                 group                                        

  P3-06          Kiểm thử       P3-02..05      P1             TODO
                 move/stop và                                 
                 command                                      
                 priority                                     

  P3-07          Kiểm thử       P3-05..06      P1             TODO
                 formation                                    
                 slots,                                       
                 crowding và                                  
                 blocked slots                                

  P3-08          Giới hạn path  P3-03..07      P1             TODO
                 requests và đo                               
                 hiệu năng                                    
  --------------------------------------------------------------------------

Nghiệm thu: - Unit không đi xuyên blockers. - Target unreachable được xử
lý. - Move/stop không để unit ở trạng thái treo. - Group không cùng dồn
vào một điểm. - Thay đổi map làm path stale được cập nhật.

## 6. Phase 4: Building Placement, Blueprint và Construction

Mục tiêu: biến building từ đối tượng có HP thành chu trình xây dựng hoàn
chỉnh.

  ------------------------------------------------------------------------------
  ID             Công việc          Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ------------------ -------------- -------------- --------------
  P4-01          Audit building     P2, P3         P0             TODO
                 definitions,                                     
                 footprint và                                     
                 placement hiện tại                               

  P4-02          Chuẩn hóa          P4-01          P0             TODO
                 placement                                        
                 validation và lý                                 
                 do invalid                                       

  P4-03          Tạo blueprint      P4-02          P0             TODO
                 lifecycle                                        

  P4-04          Định nghĩa cost,   P4-03          P1             TODO
                 material                                         
                 requirements và                                  
                 progress                                         

  P4-05          Kết nối worker     P6-01 sau khi  P1             TODO
                 construction job   Job System có                 

  P4-06          Kết nối            P5-03, P6-01   P1             TODO
                 hauling/material                                 
                 delivery                                         

  P4-07          Hoàn thiện         P4-03..06      P1             TODO
                 building khi đủ                                  
                 điều kiện                                        

  P4-08          Kiểm thử cancel,   P4-03..07      P1             TODO
                 destroy, missing                                 
                 materials                                        
  ------------------------------------------------------------------------------

Lưu ý dependency: P4-03 có thể xây trước Job System dưới dạng blueprint
state; P4-05 và P4-06 chỉ hoàn thiện khi Job/Hauling sẵn sàng.

Nghiệm thu: - Preview thể hiện footprint. - Không đặt chồng lên
terrain/prop/building không hợp lệ. - Blueprint không tự hoàn thành. -
Vật liệu được trừ/giao đúng. - Building chỉ hoàn thành khi đủ vật liệu
và work progress.

## 7. Phase 5: Items, Inventory, Storage, Hauling và Economy

Mục tiêu: tạo vòng đời tài nguyên hoàn chỉnh.

  --------------------------------------------------------------------------------
  ID             Công việc            Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------------- -------------- -------------- --------------
  P5-01          Thiết kế item        P2             P0             TODO
                 definitions và stack                               
                 rules                                              

  P5-02          Xây inventory và     P5-01, P3      P0             TODO
                 equipment APIs                                     

  P5-03          Xây storage filters, P5-01          P0             TODO
                 capacity và priority                               

  P5-04          Tạo resource-to-item P5-01..02, P2  P0             TODO
                 gathering                                          
                 transaction                                        

  P5-05          Tạo hauling flow và  P5-03..04,     P1             TODO
                 destination          P6-01                         
                 selection                                          

  P5-06          Tạo resource         P5-02..05      P1             TODO
                 ledger/transaction                                 
                 validation                                         

  P5-07          Tạo recipe và        P5-01..03      P1             TODO
                 crafting station                                   
                 definitions                                        

  P5-08          Tạo production queue P5-07          P1             TODO
                 modes                                              

  P5-09          Tạo market/trading   P5-06, P12-01  P2             TODO
                 transaction                                        
  --------------------------------------------------------------------------------

Nghiệm thu: - Không item duplication/loss. - Không inventory hoặc
storage âm/vượt capacity. - Gathered resources được đưa vào inventory
hoặc world item. - Hauling xử lý kho đầy và target biến mất. - Recipe
tiêu thụ/đầu ra chính xác.

## 8. Phase 6: Unified Job System, Priorities và Reservation

Mục tiêu: xây bộ điều phối công việc dùng chung.

  -------------------------------------------------------------------------------------
  ID             Công việc                 Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ------------------------- -------------- -------------- --------------
  P6-01          Định nghĩa Job model và   P3             P0             TODO
                 lifecycle                                               

  P6-02          Xây job availability và   P6-01          P0             TODO
                 requirement validation                                  

  P6-03          Xây reservation           P6-01..02      P0             TODO
                 acquire/release/timeout                                 

  P6-04          Xây per-pawn work type    P6-01          P1             TODO
                 toggles                                                 

  P6-05          Xây priority 1-4 và       P6-02..04      P0             TODO
                 tie-break scoring                                       

  P6-06          Kết nối pathfinding và    P6-02, P3      P0             TODO
                 target reachability                                     

  P6-07          Kết nối gather/build/haul P5, P4         P0             TODO
                 jobs                                                    

  P6-08          Failure recovery và       P6-01..07      P1             TODO
                 reason codes                                            

  P6-09          Direct orders và          P3, P6-05      P1             TODO
                 automatic job arbitration                               
  -------------------------------------------------------------------------------------

Nghiệm thu: - Không có duplicate exclusive reservation. - Reservation
luôn được giải phóng khi kết thúc. - Worker không lặp vô hạn job lỗi. -
Priority 1-4 có tác dụng rõ. - Direct order có quy tắc ưu tiên và
hủy/tạm dừng job cũ nhất quán.

## 9. Phase 7: Needs, Skills, Mood, Health, Traits và Schedule

Mục tiêu: tạo mô phỏng cá nhân có chiều sâu.

  --------------------------------------------------------------------------
  ID             Công việc      Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------- -------------- -------------- --------------
  P7-01          Pawn profile   P3, P2         P0             TODO
                 và persistent                                
                 identity                                     

  P7-02          Needs          P7-01          P0             TODO
                 definitions,                                 
                 decay và                                     
                 recovery                                     

  P7-03          Needs urgency  P7-02, P6      P0             TODO
                 và job                                       
                 interruption                                 
                 rules                                        

  P7-04          Skill          P7-01          P1             TODO
                 definitions,                                 
                 levels và work                               
                 modifiers                                    

  P7-05          Skill          P7-04          P1             TODO
                 progression từ                               
                 hoạt động                                    

  P7-06          Trait          P7-01, P7-04   P1             TODO
                 definitions và                               
                 modifier                                     
                 stacking                                     

  P7-07          Mood           P7-02, P7-06   P1             TODO
                 calculation và                               
                 mood effects                                 

  P7-08          Health         P7-01, P5      P1             TODO
                 conditions và                                
                 treatment                                    
                 rules                                        

  P7-09          Schedule       P7-02, P6      P2             TODO
                 system                                       

  P7-10          Pawn           P7-01..09      P1             TODO
                 information UI                               
  --------------------------------------------------------------------------

Nghiệm thu: - Needs cập nhật theo simulation time, không theo render
FPS. - Pawn ưu tiên đáp ứng nhu cầu khẩn cấp theo luật. - Skills ảnh
hưởng năng suất và tăng trưởng. - Traits có hiệu ứng gameplay. - Mood có
nguồn modifier truy vết được. - Health/treatment tiêu thụ vật tư đúng.

## 10. Phase 8: Farming, Animals và Production chains

  ----------------------------------------------------------------------------------
  ID             Công việc              Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ---------------------- -------------- -------------- --------------
  P8-01          Plant definitions và   P1, P2         P1             TODO
                 growth stages                                        

  P8-02          Growing zone và soil   P4/Zone, P1    P1             TODO
                 validation                                           

  P8-03          Sow/tend/harvest jobs  P6, P7         P1             TODO

  P8-04          Weather/soil modifiers P13            P2             TODO
                 cho growth                                           

  P8-05          Animal entity/species  P2, P3         P1             TODO
                 definitions                                          

  P8-06          Animal needs, diet,    P8-05, P7      P1             TODO
                 habitat và movement                                  

  P8-07          Feed/tame/breed/care   P6, P8-05..06  P2             TODO
                 jobs                                                 

  P8-08          Farm-to-storage and    P5, P8-03      P1             TODO
                 production integration                               
  ----------------------------------------------------------------------------------

Nghiệm thu: - Cây tăng trưởng theo điều kiện và thời gian. - Harvest tạo
đúng item. - Động vật có needs và vùng hoạt động. - Không có sản phẩm
xuất hiện ngoài quy trình.

## 11. Phase 9: Room, Zone và chất lượng nơi ở

  --------------------------------------------------------------------------------------
  ID             Công việc                  Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------------------- -------------- -------------- --------------
  P9-01          Wall/door topology và room P4, P1         P1             TODO
                 detection                                                

  P9-02          Room stats: area,          P9-01, P13     P2             TODO
                 temperature, cleanliness,                                
                 beauty                                                   

  P9-03          Room role: bedroom,        P9-01          P2             TODO
                 hospital, workshop,                                      
                 storage                                                  

  P9-04          Allowed/restricted area    P1, P6         P1             TODO
                 zones                                                    

  P9-05          Stockpile/growing/animal   P5, P8         P1             TODO
                 zones                                                    

  P9-06          Room/zone UI and overlays  P9-01..05      P2             TODO
  --------------------------------------------------------------------------------------

Nghiệm thu: - Room update khi tường/cửa thay đổi. - Vùng hở không được
nhận là phòng kín. - Pawn và job tuân thủ allowed area. - Zone filter
tác động đến storage/job selection.

## 12. Phase 10: Technology và progression

  ------------------------------------------------------------------------------------------
  ID             Công việc                      Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ------------------------------ -------------- -------------- --------------
  P10-01         Technology definitions/schema  P5, P7         P1             TODO

  P10-02         Research station/job           P6, P5         P1             TODO

  P10-03         Prerequisite graph validation  P10-01         P1             TODO

  P10-04         Technology effects API         P10-01         P0             TODO

  P10-05         Economy/agriculture/building   P10-02..04     P2             TODO
                 branches                                                     

  P10-06         Military/science branches      P10-02..04,    P2             TODO
                                                P11                           

  P10-07         Technology tree UI             P10-01..06     P2             TODO
  ------------------------------------------------------------------------------------------

Nghiệm thu: - Research tiêu thụ đúng thời gian và điều kiện. - Không
research khi thiếu prerequisite. - Effect thay đổi gameplay thực tế. -
Không có dependency cycle.

## 13. Phase 11: Military, Combat và Defense

  --------------------------------------------------------------------------------------------
  ID             Công việc                        Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------------------------- -------------- -------------- --------------
  P11-01         Audit existing combat/training   P3, P0         P0             TODO
                 and regression                                                 

  P11-02         Chuẩn hóa unit                   P2, P5         P1             TODO
                 role/stats/equipment definitions                               

  P11-03         Combat                           P11-01         P1             TODO
                 target/range/cooldown/damage                                   
                 rules                                                          

  P11-04         Projectile/melee consistency     P11-03         P1             TODO

  P11-05         Group                            P3, P11-01     P1             TODO
                 orders/formations/patrol/guard                                 

  P11-06         Walls, gates and defensive       P4, P11-03     P2             TODO
                 structures                                                     

  P11-07         Defeat, death and item-drop      P5, P11-03     P1             TODO
                 cleanup                                                        

  P11-08         Combat UI and feedback           P11-03..07     P2             TODO
  --------------------------------------------------------------------------------------------

Nghiệm thu: - Không phá vỡ unit selection/movement hiện có. - Target
invalid hoặc chết được xử lý. - Combat state đồng bộ với health/death. -
Walls/gates ảnh hưởng đúng đến path và combat. - Item drops không bị
duplicate.

## 14. Phase 12: Opponent AI, Faction, Settlement và Diplomacy

  ------------------------------------------------------------------------------
  ID             Công việc          Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ------------------ -------------- -------------- --------------
  P12-01         Audit opponent AI  P0, P11        P0             TODO
                 and team/empire                                  
                 model                                            

  P12-02         Faction definition P2             P1             TODO
                 and relation model                               

  P12-03         Settlement data    P12-02, P1     P1             TODO
                 and ownership                                    

  P12-04         Diplomacy state    P12-02         P2             TODO
                 transitions                                      

  P12-05         Trading            P5-09, P12-02  P2             TODO
                 integration                                      

  P12-06         Faction            P12-01..05     P2             TODO
                 economy/army                                     
                 decisions                                        

  P12-07         Quest/settlement   P12-03..06,    P3             TODO
                 interaction        P14                           
  ------------------------------------------------------------------------------

Nghiệm thu: - Relation changes affect allowed actions. - Settlement
ownership and resources persist. - Factions have independent activity at
defined simulation fidelity. - Trading updates both parties correctly.

## 15. Phase 13: Biome, Weather, Seasons và Environment

  -------------------------------------------------------------------------------------------
  ID             Công việc                       Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ------------------------------- -------------- -------------- --------------
  P13-01         Biome definitions and           P1             P1             TODO
                 generation                                                    

  P13-02         Temperature/rainfall/moisture   P13-01         P2             TODO
                 simulation                                                    

  P13-03         Weather state and duration      P13-02         P2             TODO

  P13-04         Seasonal cycle                  P13-02         P3             TODO

  P13-05         Apply weather to                P7, P8, P3     P2             TODO
                 movement/farming/health                                       

  P13-06         Weather visuals and UI          P13-03         P3             TODO
  -------------------------------------------------------------------------------------------

Nghiệm thu: - Weather state changes over simulation time. - Effects are
deterministic where seeded. - Weather impacts gameplay and is
saved/restored.

## 16. Phase 14: Event System và Storyteller

  -----------------------------------------------------------------------------------
  ID             Công việc               Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ----------------------- -------------- -------------- --------------
  P14-01         Event definitions and   P0             P1             TODO
                 trigger schema                                        

  P14-02         Trigger evaluation and  P14-01         P1             TODO
                 cooldown                                              

  P14-03         Colony                  P7, P11, P12   P2             TODO
                 state/threat/recovery                                 
                 metrics                                               

  P14-04         Storyteller profiles    P14-02..03     P2             TODO
                 and pacing rules                                      

  P14-05         Event effects,          P14-01..04, UI P2             TODO
                 notifications and                                     
                 resolution                                            

  P14-06         Event save/load and     P14-01..05,    P1             TODO
                 deterministic tests     P15                           
  -----------------------------------------------------------------------------------

Nghiệm thu: - Event có điều kiện, cooldown và kết quả rõ. - Không tạo
event khi điều kiện không hợp lệ. - Pacing tôn trọng khả năng xử lý của
colony. - Event state được save/load.

## 17. Phase 15: Save/Load và data migration

Ưu tiên triển khai nền tảng save sớm hơn giai đoạn cuối nếu các hệ thống
mới cần persistence. Hoàn thiện đầy đủ sau khi schema ổn định.

  ---------------------------------------------------------------------------------------------------
  ID             Công việc                               Phụ thuộc      Ưu tiên        Trạng thái
  -------------- --------------------------------------- -------------- -------------- --------------
  P15-01         Audit existing persistence              P0             P0             TODO

  P15-02         Save schema/version metadata            P2, P3         P0             TODO

  P15-03         Serialize map/entities/resources        P15-02         P0             TODO

  P15-04         Serialize                               P4..07, P15-02 P0             TODO
                 inventory/jobs/reservations/buildings                                 

  P15-05         Serialize colony/faction/events/weather P7..14, P15-02 P1             TODO

  P15-06         Load ordering and reference restoration P15-03..05     P0             TODO

  P15-07         Migration and invalid data handling     P15-02..06     P1             TODO

  P15-08         Save/load round-trip regression suite   P15-03..07     P0             TODO
  ---------------------------------------------------------------------------------------------------

Nghiệm thu: - Save-load-save không làm mất hoặc nhân đôi dữ liệu. -
Job/reservation không bị treo. - Map seed, entity IDs và references ổn
định. - Save lỗi không ghi đè bản tốt.

## 18. Phase 16: UI, UX, balancing và content

  --------------------------------------------------------------------------------
  ID             Công việc            Phụ thuộc      Ưu tiên        Trạng thái
  -------------- -------------------- -------------- -------------- --------------
  P16-01         Audit existing UI    P0             P1             TODO
                 and input flow                                     

  P16-02         Main HUD, clock and  P1, economy    P1             TODO
                 resource overview                                  

  P16-03         Pawn/building/item   P7, P4, P5     P1             TODO
                 detail panels                                      

  P16-04         Work priority and    P6, P9         P1             TODO
                 zone UI                                            

  P16-05         Notifications and    P14, UI        P2             TODO
                 camera navigation                                  

  P16-06         Minimap and          P1, P3         P2             TODO
                 strategic overlays                                 

  P16-07         Asset integration    Data           P2             TODO
                 and animation states definitions                   

  P16-08         Balance costs,       Core loops     P2             TODO
                 yields, times and                                  
                 combat                                             
  --------------------------------------------------------------------------------

Nghiệm thu: - UI phản ánh state thật. - Mọi action UI gửi command hợp
lệ. - Không có nút giả hoặc panel hiển thị dữ liệu hard-code. - Asset
missing có fallback và log rõ.

## 19. Phase 17: Performance, stability và release readiness

  -----------------------------------------------------------------------------------
  ID             Công việc               Phụ thuộc      Ưu tiên        Trạng thái
  -------------- ----------------------- -------------- -------------- --------------
  P17-01         Add profiling metrics   P0             P1             TODO

  P17-02         Stress test many        Core systems   P1             TODO
                 units/props/buildings                                 

  P17-03         Optimize pathfinding    P17-01..02     P1             TODO
                 and spatial queries                                   

  P17-04         Optimize scheduler and  P17-01..02     P1             TODO
                 simulation frequency                                  

  P17-05         Memory/resource leak    Core systems   P1             TODO
                 checks                                                

  P17-06         Full gameplay           All core       P0             TODO
                 acceptance scenario     phases                        

  P17-07         Fix regression and      P17-06         P0             TODO
                 critical defects                                      

  P17-08         Final docs and known    All            P1             TODO
                 issues report                                         
  -----------------------------------------------------------------------------------

Nghiệm thu: - Full gameplay loop hoàn thành. - Pause/speed không làm sai
simulation. - Stress test có số liệu. - Không có blocker/crash trong
kịch bản nghiệm thu. - Known issues được liệt kê trung thực.

## 20. Dependency overview

``` text
Phase 0 Audit
   |
   v
Phase 1 Map/Grid/Terrain
   |
   v
Phase 2 Props/Entities/Resources
   |
   v
Phase 3 Units/Movement/Commands
   |             \
   v              v
Phase 4 Building  Phase 6 Job System <--- Phase 5 Items/Storage/Economy
   \              /
    \            /
     v          v
      Phase 7 Colony simulation
          |
          v
      Phase 8 Farming/Animals
          |
          v
      Phase 9 Rooms/Zones
          |
          v
      Phase 10 Technology
          |
          v
      Phase 11 Military
          |
          v
      Phase 12 Factions/Diplomacy
          |
          v
      Phase 13 Weather/Environment
          |
          v
      Phase 14 Events/Storyteller

Phase 15 Save/Load: build foundation early, extend with every phase.
Phase 16 UI/UX: implement alongside each feature, not only at the end.
Phase 17 Performance/Acceptance: measure continuously, final stress pass at end.
```

## 21. Current sprint template

Agent phải sao chép mẫu này cho từng sprint, không xóa lịch sử sprint
trước.

### Sprint: \[ID and title\]

Goal: Scope: Dependencies: Risks:

  ------------------------------------------------------------------------------
  Task ID     Task        Files/modules   Acceptance     Status      Test result
                                          criteria                   
  ----------- ----------- --------------- -------------- ----------- -----------
  S-001       \[task\]    \[paths\]       \[observable   TODO        Not run
                                          result\]                   

  ------------------------------------------------------------------------------

Completed: - None yet.

In progress: - None yet.

Blocked: - None yet.

Regression checks: - \[commands/tests/gameplay checks\]

Decision log: - \[date\] \[decision\] \[reason\]

## 22. Work log

  --------------------------------------------------------------------------
  Date         Phase/Task   Change      Tests run   Result      Follow-up
                            summary                             
  ------------ ------------ ----------- ----------- ----------- ------------
  YYYY-MM-DD   P0           Initial     Not run     TODO        Inspect
                            audit                               repository
                            pending                             

  --------------------------------------------------------------------------

## 23. Release acceptance checklist

-   [ ] Game starts from documented command.
-   [ ] Map generation works and seed behavior is verified.
-   [ ] Units move and respond to direct commands.
-   [ ] Colony workers select jobs and respect priority.
-   [ ] Reservations prevent duplicate work.
-   [ ] Resources flow from nodes to inventory/storage.
-   [ ] Buildings require materials and construction work.
-   [ ] Needs/skills/health influence pawn behavior.
-   [ ] Farming and animal systems work if included in release scope.
-   [ ] Production and technology effects work.
-   [ ] Military and combat remain functional.
-   [ ] Factions/events/environment work if included in release scope.
-   [ ] Save/load restores complete simulation state.
-   [ ] Performance has been measured under representative load.
-   [ ] No known critical regression remains.
-   [ ] FEATURES.md matches verified implementation.
-   [ ] ARCHITECTURE.md matches actual architecture.
