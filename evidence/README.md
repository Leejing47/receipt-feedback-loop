# 成员 B：工作过程截图与证据

每张截图保存于单独目录，命令记录包含 `screenshot.png`、`说明.md`、`record.html`、`record.json` 和 `output.log`。第 36 项为实际本地实时看板截图，另保存 API 状态快照及截图摘要。

截图类型是**浏览器对本地真实命令记录页面的截图**，不是用户桌面或终端窗口截图。页面内的命令、时间、退出码和输出均来自实际执行，日志和摘要可复查；不使用图像生成工具制作运行结果。

## 当前截图目录

- `01_environment`：独立环境与运行时检查，说明硬件和依赖是否实际可用。
- `02_data_validation`：合成夹具的数据验收测试，覆盖冷启动预算、候选真值、泄漏和文件完整性。
- `03_selection`：随机种子重放、三轮预算、真实反馈去重与不确定性覆盖测试。
- `04_metrics_and_gates`：OCR/CER/AP50、金额规则、测试锁、模型包与验证集准入测试。
- `05_all_tests`：完整核心测试结果及本次工程交付范围。
- `06_initial_assets`：官方初始权重的来源、真实摘要、字节数及固定源码提交。
- `07_runtime_smoke`：首次真实模型图导出**失败**，记录 Paddle C++ 对中文输出路径的兼容问题。
- `08_runtime_smoke_fixed`：采用临时英文盘符后，同样的初始图导出与 OCR 裁图识别**通过**。
- `09_training_entry`：固定官方训练入口的实际依赖导入与参数检查，不执行训练。
- `10_final_tests`：包含中文路径兼容检查的最终工程测试，以该记录中的数量和结果为准。
- `11_a_legacy_readability`：收到 A 的真实旧格式包后，实际核对 ZIP SHA256、全部 662 个文件以及 24/6 数据和 597 张 OCR 裁图；不作为 ds-r0 验收。
- `12_a_contract_tests`：不可读行、金额真值、单样本和 Label Studio 格式等 21 项新测试通过。
- `13_after_a_contract_all_tests`：接入 A 最终契约后的完整回归，59 项通过，以此为当前回归数量。
- `14_a_training_compatibility`：在隔离副本上的 YOLO/OCR 各 1 轮实际训练，验证反传和保存，不作为正式 R0 或最终精度成绩。
- `15_a_sample_0026_validation`：对 A 首张最终结构样本实际运行 `validate-sample`，14 框结构通过；视觉复核结果和打码区范围待办见 [首样本验收](../docs/给成员A_cord_train_0026_首样本验收.md)。
- `16_a_scope_confirmation`：实际读取 A 固定提交 `21c73e9` 中的标注范围补充；与既有视觉复核结合后，首样本的覆盖待办解除，验收通过。截图证明所读文档内容，不是整包验证或新增模型精度实验。
- `17_a_test_scope_decision`：测试集逐图复核与冻结确认文档的实际读取记录，记录 100 图复核方案、5 张缺金额的处理和分母规则；不代表测试图已复核、测试已锁定或候选包已通过。
- `18_b_first_remote_push`：B 分支首次实际 push 到 GitHub；此前本地提交尚未同步，现已补齐远端可见性。
- `19_b_c_integration_tests`：新增联调模型用途和准入隔离检查后的完整回归，63 项通过。
- `20_ds_r0_v1_validation`：实际对正式 R0 目录运行 `receipt_b validate`，24/6/120 通过；运行时原 ZIP 尚未定位。
- `21_ds_r0_v1_archive`：随后找到原 ZIP，实际核对 320,685,635 字节、A 提供的 SHA256 及全部 182 个成员与目录一致性，补齐上一组的原 ZIP 核验。
- `22_c_real_integration_bundle`：真实 OCR 与 ONNX 已导出，但低阈值 AP 输入出现裁剪后零面积框而失败；保留该失败，不作为联调通过。
- `23_c_empty_box_regression`：统一空框过滤后的完整回归，64 项通过。
- `24_c_real_integration_retry`：修复后在独立目录重跑，Torch/ONNX 实际推理、旧 6 图评估和 CPU 计时通过；只作为联调产物，默认阈值检测为空。
- `25_installed_workspace_regression`：wheel 在另一服务中文工作目录中使用模型路径的回归及完整测试，65 项通过。
- `26_installed_wheel_real_inference`：隔离安装 wheel 后真实加载、0.001 阈值输出 300 个框/157 条非空转录，准入检查明确拒绝联调用途；样例不是可靠识别成绩。
- `27_b_github_publication`：实际创建私有仓库联调预发布、上传 4 个附件并核对 GitHub 返回的 SHA256，以及创建 [PR #1](https://github.com/Leejing47/receipt-feedback-loop/pull/1)；main 未合并。
- `28_c_feedback_contract_review`：只读核对 C 固定提交 6ed5b16，在独立 SQLite/合成候选中复现合并请求重复计票和队列导出改变 FB 排名；退出码 2 为发现契约问题，不是实际实验结果。
- `29_c_feedback_schema_regression`：增加 C 额外字段、无协议反馈拒绝与独立事件计数检查后的完整回归，68 项通过；这不代表 C 的聚合导出已修复。
- `30_protocol_optional_attribution`：取消助手自行加入的实名签名硬门槛后，空/缺省归属信息可冻结、缺阈值仍拒绝，完整 71 项回归通过；没有生成正式实验协议。
- `31_c_feedback_fix_acceptance`：C `04fcfd6` 修复复验通过，22 行原样例摘要匹配；合成存储的重试、事件、过滤和排序均符合要求，原 Mock 样例仍被正式 FB 拒绝。
- `32_formal_training_entry_regression`：采用正式技术参数、训练阶段记录及固定线程设置后的完整回归，71 项通过。
- `33_formal_protocol_freeze`：实际生成正式技术协议，固定配置、共同初始权重、数据身份和干净代码提交；归属备注空白，不声明三方签署。
- `34_formal_R0_preflight`：从固定提交的独立工作树实际准备 24 图/430 训练行、6 图/157 验证行的两种训练格式，未执行训练。
- `35_R0_live_training`：后台正式 R0 的真实进度快照：YOLO 40 轮完成且损失有限，OCR 30 轮进行中；不是双网络已完成或准入成功。

以实际存在的目录及各自说明为准；尚未生成的条目不代表已经完成。正式 R0 已有训练过程截图；完整双模型最终质量、七条主账、策略提升和轻量化效果仍需真实完成后补充，不把进度记录当最终成绩。

- `36_live_training_dashboard`：实际本机只读看板，显示后台进程、40 轮检测结果、OCR 进度和验证曲线；注明训练内 OCR 验证只覆盖预计 144/157 行，不能作为最终准入结果。此截图是静态记录，看板仅当前电脑可访问。

## 补充截图的方法

最新补充：

- `37_a_protocol_reply_verification`：临时诊断脚本未加入项目导入路径，导入 `receipt_b` 失败；保留真实错误，不作为规则验收通过。
- `38_a_protocol_reply_verification_fixed`：修正诊断脚本导入路径后，原协议字节、冻结源码及选样口径清单摘要核对一致，7 项选样合成测试通过；运行快照显示 OCR 第 26/30 轮。该记录不构成真实 FB 反馈或最终精度。
- `39_R0_completed_validation_and_handoff`：72 项回归通过；R0 实际双模型及内部摘要核对通过，完整 6 图/157 行验证保存，检测、端到端和金额三项未达门槛，B 机器结果单独记录。
- `40_R0_wheel_runtime_and_RD1`：receipt_b 0.1.2 wheel 隔离导入、加载 Torch/ONNX 和真实默认阈值预测成功；不是 pool 反馈，RD1 尚未训练。
- `41_R0_completed_dashboard`：保留完成页首次视觉复核发现的显示问题，API 字段变量覆盖导致页面渲染中断；模型及指标未受影响，不作为显示验收通过。
- `42_R0_completed_dashboard_fixed`：修正显示问题并新增回归后完整 73 项通过，浏览器渲染后的 DOM 和真实指标检查通过，保存完成页截图、API 快照与说明。
- `43_R0_private_release_publication`：真实 R0 私有仓库预发布，4 个附件均核对 GitHub 返回的字节数及 SHA256，PR #1 更新且未合并；不代表模型已准入或已完成真实 FB。
- `44_R0_visual_review_and_defense`：为 29 日答辩生成真实保存结果对照页，验证全部 6 张原图和浏览器渲染；页面支持原图、人工框、预测框、文字及总额对比。含验证原图/标注的页面和 6 张截图仅保存在本机 `outputs/R0/visual-review/`，本证据目录只保存无原图标注的摘要与命令记录，不是实时推理或新增反馈。
- `45_current_work_A_B_C`：按最新 A/C 分支和 B 实际工作区核对模型效果与闭环待办。A 记录为 RD1 20 张预标注、0 张人工提交；B 只有正式 R0 和 RD1 选样清单，其余六模型未训练。记录静态核对范围及本地可转发模型 ZIP 摘要，不声称组员没有本地工作，也不声称本次已改善模型效果。
- `46_RD1_validate`：收到 RD1 后实际运行 validate，退出码 0、状态 validated，划分 44/6/100 和固定验证指纹正确；不构成全量文字人工认证。
- `47_RD1_training_preflight`：原冻结源码训练预检失败，定位一条 `U+00B7` 不在英文 OCR 字典中；保留真实失败记录，尚未开训。
- `48_RD1_A_confirmed_revision`：核对 A `483d9b8` 明确确认后，在独立副本应用一字符转写，校验只有标注/清单/快照 3 文件变化，原 v1 不变，保留审计与未全量人工复读限制。
- `49_RD1_revised_validate_and_preflight`：修订版全部 961 条可读行兼容，validate 和冻结源码预检成功；44 训练图、804 训练 OCR 裁图、157 验证裁图。第 47 项失败不覆盖。
- `50_RD1_live_training`：读取真实工作进程、训练主记录和有限损失的实际训练输出，确认 RD1 已从共同初始权重正式开训；仅启动快照，不是最终成绩或准入。
- `51_A_receipt_and_RD1_retry`：核对 A 回执及 GitHub 远端工件，保留原 OCR 第 2 轮退出的失败记录，确认同数据、同参数、共同初始权重的独立重试已启动；新增退出诊断不代表根因已解决，1 条反馈样例不构成正式 FB1。
- `52_A_timing_template_v2`：实际读取 A 补充 CSV，核对 12 个字段并保留原字节副本及 SHA256；模板仅有表头，下一轮可用，不产生本轮人工耗时或效率结论。
- `53_RD1_progress_and_RD2_selection`：实际读取存活训练进程和 step 80，已超过原失败前最后 step 60，根因仍未知；按冻结源码和 seed 2028 从本分支剩余 100 图冻结 RD2 的 20 张，供 A 并行准备，未读取新真值或模型预测，不代表 RD2 已训练。
- `54_RD1_stability_speed_audit`：实际核对防休眠、故障堆栈与退出码记录，确认当前 OCR 为 CPU 版 4 线程，记录显卡、内存和磁盘余量，并只读查到同版本 GPU 包；没有测得 GPU 提速，也不能用当前资源倒推旧退出根因。
- `55_D_storage_and_cloud_preparation`：实际核验 D 盘 8 个迁移内容文件的字节数和摘要、缓存启动器及只读环境探测脚本；用户截图为总量 100、剩余 90.90 机时。只在本机核验，不表示已登录或启动 Cloud Studio；本机 GPU 试验暂停，正式 RD1 继续运行。
- `56_CloudStudio_starter_package`：D 盘单文件启动 ZIP 实际核验通过，准备函数在本机 D 盘恢复冻结代码和 R0/RD1 快照成功；T4、Python 3.11.1 与关机时间来自用户截图。不是云端安装、GPU 短训或正式训练，待用户上传后回传实际环境报告。
- `57_local_GPU_tensor_backward`：用户选择本机加速后，D 盘 GPU Paddle 实际张量与卷积反向传播通过；不是完整训练或精度结果。
- `58_local_GPU_OCR_short_training`：160 裁图短测进程退出 0、9 批损失有限，但检查脚本预期 10 批，故证据退出 1；保留检查失败，不改写为训练崩溃或通过。
- `59_local_GPU_full_data_export`：完整 RD1 804 条训练裁图三轮、训练内验证和 OCR 导出实际通过，共 56.593 秒、中位批耗时 0.2734 秒；不是 30 轮正式模型或完整验证成绩。
- `60_local_GPU_protocol_and_runtime`：新 GPU 协议核对、Torch GPU 卷积和旧 R0 完整 CPU 推理通过，确认依赖兼容；不代表新模型质量或 C 机器准入。
- `61_local_GPU_formal_start`：显式保留旧 CPU 尝试后，从共同初始权重实际启动新 GPU 协议下的 R0 → RD1 队列，全部大输出在 D 盘；是启动快照，预计时间不是完成承诺。
- `62_local_GPU_R0_RD1_completed`：两个 GPU 模型全流程成功结束，双后端完整 6 图/157 行验证、每后端 30 次计时及 4 行/2 模型账本核对通过，D 盘约43MB模型交付包摘要通过。AP50、端到端与金额仍未过线，未冒充 C 准入、七模型完成或最终测试。
- `63_C_GPU_FB1_delivery_validation`：实际收到 C 新运行时原始 ZIP，12 个文件摘要、20 个事件/预测/图片映射和原图重算通过；复算 C 的完整计时与准入，仍有四项未过线。事件时间是服务器提交时间，不作为人工耗时或人工认证。
- `64_GPU_FB1_selection_and_A_handoff`：按冻结源码正式生成 20 张 FB1 名单，验证唯一性和历史，核对给 A 的约40KB私有包；未收到 A 的 ds-fb1-v1 标签快照，未开训，不将原始事件和预测上传 Git。
- `65_RD2_validate`：实际运行 RD2 快照 validate，通过 64/6/80 与固定验证指纹检查；保留 A 未全量逐字复读和工时未知披露。
- `66_RD2_frozen_GPU_preflight`：冻结 GPU 源码实际预检通过，准备 1110 条训练裁图和157条验证裁图；这是准备记录，不是模型成绩。
- `67_RD2_GPU_training_started`：D 盘 RD2 实际工作进程启动，核对冻结源码、64 图/1110 训练裁图、157 验证裁图及精确清单文件集合；尚未有 RD2 完整结果，FB1 仍等 A 标注快照。
- `68_RD2_GPU_completed`：RD2训练、导出与双后端完整评估成功结束，共约24分钟；端到端99/157、总额5/6，B预检查仅AP50未过线，保存AP50回落等实际结果。当前3模型6行账本，未宣称C目标机准入或最终测试完成。
- `69_FB1_snapshot_validate`：实际验收 FB1 44/6/100、独立 R0 父链、202 个清单文件和20任务映射；保留 A 最终人工确认与复核范围，不将 C 候选纠错直接入训。
- `70_FB1_GPU_preflight`：冻结 GPU 源码实际预检通过，735 条训练裁图、157 条验证裁图；此时尚未启动正式训练。
- `71_FB1_GPU_start_RD3_selection`：核对FB1正式GPU工作进程与实际启动时点，原先仅预检的记录保留；同时按seed2029提前冻结RD3，三轮RD共60图无重复。FB1训练结果及RD3数据仍未完成。
- `72_FB1_GPU_completed_same_budget`：FB1全流程完成、双后端质量一致；同44图比较端到端和金额好于RD1，AP50更低且未过线。核对4模型8行账本及给C的FB1包、100张FB2候选身份，未宣称C准入或最终测试完成。
- `73_RD3_snapshot_validate`：实际验收RD3 84/6/60与242文件，核对RD2父快照字节及0037的显式复查差异，原FB1未改。
- `74_RD3_GPU_preflight`：冻结GPU源码实际预检成功，1456训练裁图/157验证裁图；仅准备输入，不作为完整训练成绩。
- `75_RD3_GPU_training_started`：RD3正式GPU工作进程和启动时间核对，84图/1456训练裁图与冻结源码相符；给A的验收开训回执随B分支推送，未提前声称训练完成。
- `76_RD3_GPU_completed`：实际核对RD3全流程完成、Torch/ONNX质量一致及5模型10行账本；AP50升至69.12%仍未过线，端到端98/157、总额4/6较RD2回落，保留失败门槛。三轮RD已完成，FB2/FB3、C目标机RD3准入及锁定测试尚未完成。
- `77_FB2_candidate_images_and_handoff`：实际从已验收FB1快照核对100张允许候选原图摘要，生成D盘仅含原图与清单的交付ZIP，103个文件摘要及CRC通过；不代表已发送给C、已收到FB2反馈或启动训练，C收FB1情况仅按用户转述记录。
- `78_FB2_C_delivery_validation`：首次核验ZIP/包内摘要后，在读取本机协议时路径错误退出1；不冒充100图完整核验通过，原失败日志保留。
- `79_FB2_C_delivery_validation_fixed`：修正实际协议位置，核验到事件状态时因C使用manual_confirmed而退出1；保留差异，未静默修改事件。
- `80_FB2_C_structured_checks_passed`：明确manual_confirmed仅为C确认、尚待A审核后，100图摘要/预测/映射、1962条保存预测行和20条事件检查通过；不是C远程实测或金额真值认证。
- `81_FB2_selection_frozen_A_handoff`：冻结源码按未改写事件与FB1历史生成20张FB2清单，核对D盘私有A包；20图金额核对为17明确一致、1修正差异、2待A判断。尚未收到A真值或训练FB2，原图/逐图金额核对文件不进Git。
- `82_FB2_A_GitHub_delivery_preparation`：用户随后指定GitHub交付；实际核实仓库为private，将原400765字节ZIP复制进handoffs/A并核对冻结文件、CRC和包内摘要。此图记录推送前准备，下载入口随提交发布；不声称A已下载或标注完成。
- `83_FB2_snapshot_integrity`：实际核对A正式FB2快照预期ZIP摘要、222文件、150图身份、父50标注字节、新20图及9张复用审计；A三张重点金额确认已回收，保留未全量逐字复读披露。
- `84_FB2_receipt_b_validate`：D盘冻结源码CLI实际validate退出0，64/6/80及固定验证指纹相符；尚非训练精度。
- `85_FB2_GPU_preflight`：实际冻结GPU worker预检通过，准备994训练OCR裁图/157验证裁图，未改字典或临时调整轮数。
- `86_FB2_GPU_training_started`：核对正式FB2进程、实际启动时间和D盘日志位置；5模型完成、FB2进行中，尚无FB2完整指标或C目标机准入。
- `87_FB2_GPU_completed_and_FB3_handoff`：实际核对FB2全流程完成、退出0、双后端指标/各30次计时与6模型12行账本，准备给C的真实FB2模型及剩余80图身份包并核验全部摘要。AP50首次过70%，总额4/6仍失败；未声称C准入、FB3或最终测试完成。
- `88_FB3_feedback_and_C_FB2_validation`：实际核对C原包CRC/12文件摘要、80候选身份和20条事件/预测/映射；复算C目标机FB2完整质量、30次计时及金额/P95失败项。未远程调用C，事件时间不作人工耗时。
- `89_FB3_selection_frozen_A_GitHub_handoff`：实际按冻结源码及FB1/FB2历史生成最后20图FB3名单，核验73925字节A复核包及私有GitHub交付准备；原事件不改，0544/0695金额语义及0295重叠错字交A复核。尚未收到ds-fb3-v1或训练FB3。
- `90_FB3_snapshot_integrity`：实际核对A正式FB3 ZIP预期摘要、242文件、150图身份、父70标注字节及20图最终统计；保留A复核范围、0321文字和0777模糊标记披露，不改标签。
- `91_FB3_receipt_b_validate`：D盘冻结源码CLI实际validate退出0，84/6/60与固定验证指纹相符；不是训练结果。
- `92_FB3_GPU_preflight`：冻结GPU worker预检通过，1401训练OCR裁图/157验证裁图，三轮FB历史、字典与初始权重检查通过。
- `93_FB3_GPU_training_started`：核对正式最后一轮FB3工作进程、实际启动时点与D盘日志；当前6模型完成、FB3进行中，尚无七模型完成或最终测试结论。
- `94_FB3_completed_seven_models_locked`：实际核对FB3完成退出0，归档7模型14行账本及同预算图，校验七个完整bundle并生成最终模型锁及C交付包；FB3检测/金额仍失败，未读取测试真值或声称C准入。
- `95_seven_model_replay_and_final_test_plan`：从14组保留预测复算指标、84条逐图错误及双后端表，冻结接收test前的测试方案；核对A c653999更正证据。仅使用固定验证，最终100图测试与C最终验收尚未完成。
- `96_locked_test_acceptance`：先验证七模型及方案/清单原字节锁，再授权验收A的202文件测试快照；100图、1325可读行、94有效金额、6null和无划分重叠均相符。截图仅摘要统计，测试内容留D盘。
- `97_final_test_queue_started`：实际核对七模型最终测试队列及当前CLI进程，按原Torch/CPU4方案逐模型评估；不上传原始测试内容、不称最终七模型结果已齐或C已准入。
- `98_C_fixed_validation_handoff`：实际按原R0验证子集提取6图/6标注，逐字节和af77d14f…验证指纹核对通过，冻结FB3按val授权成功；7.8MB私有验证包CRC及16文件摘要通过。不含独立100图测试，尚未收到C实机复评或准入通过。
- `99_A_fixed_validation_equivalence`：实际核对A补交7913873字节固定验证ZIP及18文件摘要，6图/6标注与原版本逐字节相同，157行JSONL和CSV框/文字/金额逐项通过。A无需重做，C可继续用B已发布的CLI验证包；未替换数据或重启最终测试，未把数据接收写成C复评或准入完成。
- `100_shutdown_records_and_recovery_preflight`：关机后实际核对R0/FB1完整100图预测、1325条裁图预测及6文件摘要，原FB2中断日志保留；七模型、冻结源码/方案与原测试清单重新核验通过。仅准备恢复材料，此时尚未恢复运行。
- `101_recovery_launcher_path_fix`：实际读取保留的首次启动器CommandNotFoundException日志，核对错误发生在评估启动前；D盘ASCII启动器及原缓存脚本一致，队列在修复后才启动。该截图的退出0代表诊断通过，不代表首次启动成功。
- `102_final_test_recovered_and_running`：实际核对12月29日09:06的恢复队列和FB2真实Python工作进程，R0/FB1六文件摘要不变、原Torch/CPU4参数和D盘缓存生效；当前2/7，未宣称全部最终测试或C准入完成。
- `103_final_test_completed_and_replayed`：实际核对14:02七模型最终测试完成、原模型/源码/协议/测试锁，从7组保存预测复算全部指标与700条逐图错误并归档独立测试结果。原始预测不重跑、不调参，逐图错误和金额案例留D盘；测试揭示泛化差距与第三轮反馈回落，不冒充C实机验收或生产准入。
- `104_A_final_closeout_review`：实际核对A原回执所列三份B文件摘要和88f3409索引内容；确认A本次仅更新索引与进度、未改报告，按12图效率试验披露局限关闭数据侧。截图本体未在Git中且未由B目视核验，最终报告整合和非测试素材交接仍需完成，不冒充正式20图对照或C准入通过。

- `105_main_integration_tests`：整合A/B/C后实际运行全部90项联合测试，全部通过；仅有14条依赖弃用提示，未做真实模型重新训练或最终测试。
- `106_merged_service_HTTP_smoke`：实际启动本机uvicorn，网页/健康/配置/队列/合成上传预测/图片回读全部200，临时进程已关闭；R0-mock与合成图片不算真实OCR效果或C目标机准入。

在仓库根目录使用独立环境运行，例如：

```powershell
& .\.venv-b\Scripts\python.exe scripts/capture_evidence.py --id YYYYMMDD_new_training_record --title '实际任务名称' --meaning '实际记录所证明的内容' --limitation '本次记录的实际限制' -- <真实命令及参数>
```

每次使用新的 ID，不能覆盖历史证据。运行失败也保留失败日志和截图；成功重试应使用另一 ID 并注明修复项。正式日志可能含本地路径或样本信息，分享前由成员 B 检查脱敏。
