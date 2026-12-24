# iT32R 固件功能移植

实验版基于神牛 **iT32R V1.02**，提供固定 0.1 档和拨轮切换，并可选开启 1/256 低功率与本机造型灯快捷键。拨轮切换移植了 iT32-unleashed v1.6.1 的操作方式，使用 iT32R 自己的功率步进器和滑条刷新函数。 [神牛 iT32R 产品固件](https://www.godox.com.cn/product-e/iT32R.html)

<img src="docs/media/it32r-project-cover.png" alt="iT32R V1.02 实验固件介绍，分体 RX 长按 MENU 下发功率，合体 Gr 支持 A/B/C 组低功率调节" width="420">

[观看分组调光实机演示（MP4）](docs/media/it32r-demo.mp4)

| 构建选项 | 使用方式 |
| --- | --- |
| `fine-step` | 开机和恢复默认设置后固定使用 0.1 档 |
| `wheel-toggle` | 默认 1/3 档。在单灯或 TX 单组的 M 模式，把功率调到 1/1，再向加功率方向拨 5 下切到 0.1 档。向下拨一次可解除锁存。回到 1/1 再向上拨 5 下可切回 1/3 档。 |
| `--power-256` | 将常规 M 档和 S1/S2 的最低功率设为 1/256。机顶 HSS 继续使用原厂 1/16 下限。 |
| `--lamp-shortcut` | 长按物理 MENU 开关本机造型灯，短按在松手时执行原厂菜单操作。亮度仍由原厂菜单控制。 |
| `--nikon-rear` | 实验性 X5N 选项，将尼康机身的后帘状态保留到 TX 的 TTL 和 M 模式。 |
| `--rx-group-push` | 分组低功率实机测试版。合体 TX 的 Gr 界面和分体 RX 的 M 模式均可给 A/B/C 组设置 1/256、1/512。分体 RX 长按 MENU 下发。 |

## 构建

从神牛官网下载 `Godox_Firmware_iT32R_V1.02.zip`。脚本接受官方 ZIP 或解包后的 BIN，校验输入文件的 SHA-256，生成的文件放在独立目录，便于保留原厂包。

```powershell
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step
python -m pip install keystone-engine==0.9.2
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/wheel-toggle --profile wheel-toggle
```

扩展实验版同时启用拨轮切换、1/256 和本机造型灯快捷键。造型灯逻辑由 C 源码交叉编译到 Cortex-M4 Thumb。

```powershell
python -m pip install ziglang==0.17.1 pyelftools==0.33 keystone-engine==0.9.2 unicorn==2.1.4
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/extended --profile wheel-toggle --power-256 --lamp-shortcut
python verify_extensions.py Godox_Firmware_iT32R_V1.02.zip build/extended/iT32R_V1.02.bin
```

各个目录分别输出 `iT32R_V1.02.bin`。实验版仍显示 V1.02，文件夹名称和 SHA-256 用于区分原厂包与实验包。

| BIN | SHA-256 |
| --- | --- |
| 原厂 V1.02 | `42292e1dc1b80e85564af0d586e7eab08a2c671a1c4a756e5d561f5b1a4ddb13` |
| 固定 0.1 档 | `492ff5160a81cec2720e06b3989d272668047399420c2ea27fd8ac0b9fed9ec6` |
| 拨轮切换 | `79f86a354552c954cc54a7e9c072c97bc77e7e500e9f0c5a997b12609bfb6f9b` |
| 扩展版，以上固定工具版本构建 | `4b52aa2b0eb5599e7cf16f7ceb76aa5f23ab36cd932a70ecb065acb490536f8c` |
| 扩展版加 X5N 后帘 | `f1fafb9b3b0247b4b9830cbef5399ba80d23f212a00f13690f55476f084e61c6` |

## 固件对比

iT32R V1.02 与 iT32 V1.18 的主体都为 921,600 字节。灯体 App 区 `0x000000–0x09FFFF` 有 494,369 字节差异，初始栈指针和部分异常向量也不同。两份原厂包的内嵌 X5 区 `0x0A0000–0x0E0FFF` 完全相同。功能移植以 iT32R 灯体代码和 RAM 布局为准。

| iT32R 虚拟地址 | 用途 |
| --- | --- |
| `0x20000115` | 共享步长标志，`1` 选 1/3 档，`0` 选 0.1 档 |
| `0x08015178`、`0x080152C0` | 初始化流程中的两处步长写入 |
| `0x08023F7E` | 恢复默认设置时的步长写入 |
| `0x0802E4E4` | 原厂手动功率步进器，继续使用原有边界判断 |

固定档版本改动 4 个指令字节。拨轮版本挂接 4 处加功率、6 处减功率、1 处拨轮轮询结束和 2 处状态初始化入口。每轮轮询最多计一次，避免同一轮的加速重复计数。切换后继续向上拨会保持当前步长，向下拨或离开 1/1 后再次向上拨可解除该状态。

拨轮状态使用 `0x2001FBC4–0x2001FBC5`，位于 V1.02 初始栈顶 `0x2001FBC0` 的上方。静态检查了该段的 PC 相对字面量引用，原厂引导复位标志位于 `0x2001FFF0`。构建时检查入口原始指令与目标 Flash 填充区。向量表、原厂功率查表及 X5 镜像逐字节保留。

1/256 移植按 iT32R V1.02 的指令重做了 88 处映射，覆盖步进器、显示、设置恢复和滑条。M 和 S1/S2 各自已有 81 项原厂脉宽表。仿真验证了两条模式的边界、OFF 保留及机顶 HSS 下限。造型灯按键扫描只提交请求，主循环执行 [C 功能代码](firmware/lamp.c)。无线组造型灯仍走原厂路径。

1/512 需要圆头硬件的脉宽实测。额外分组涉及 iT32R 的数组、X5 协议和品牌模式。远程变焦、全局 TCM 和预设也需要独立验证，尚未纳入扩展版。

## 源码开发和 X5N

灯体可采用 **C 功能代码 + 少量 Thumb 入口 + 原厂驱动**。本仓库的 MENU 功能已经编译并链接到 V1.02 的 App 空闲区，构建器核对 ELF 的架构、入口和存储区，仿真执行实际编译出的代码。新 UI 可以参考公开 LVGL API，接入原厂镜像时仍需逐个核对固件中对应函数、结构和调用约定。CMSIS 提供核心和启动接口，完整重写还需要灯体 MCU 型号、BSP、屏幕和触摸接口、闪光电源和温控逻辑、X 系统及热靴协议。目前未找到神牛公开的整机应用 SDK。 [CMSIS 文档](https://arm-software.github.io/CMSIS_6/latest/General/index.html) · [LVGL 8.2 文档](https://docs.lvgl.io/8.2/)

X5N 实物丝印为 `LX32 / F030C8T6 / V1RR2 / 6201`。极海资料确认 LX32F030 系列使用 Cortex-M0+。V1.02 内嵌 X5N 镜像在文件偏移 `0x0A0000`，长 32 KiB，App 装载基址 `0x08002000`，Thumb 复位向量 `0x0800213D`。查到极海的公开 SDK 索引和 APM32F0xx 资料，但尚未确认精确覆盖此 LX32 料号的设备包。采用同类 F030 的 GPIO、SPI 或链接脚本前，需要核对该芯片的寄存器和封装。 [LX32F030 系列资料](https://geehy-en.mod-softs.com/product/fifth/LX32F030) · [极海 SDK 索引](https://github.com/GeehySemi/Geehy-MCU-SDK)

X5N 固件中可见 `PB3` 提供时钟、`PB5` 切换收发方向，`PA15` 是事务控制候选。GPIO 到外侧 P1–P6 的连接还需实测。ESP32-C3 可以用 ESP-IDF 单独实现兼容通信，保留 X5N 自己的固件。需要在 iT32R 与 X5N 实际合体时同步采样并确认电压、线路映射与时序。

### 灯体主控线索

| V1.02 App 证据 | 固件解析 |
| --- | --- |
| 向量表前两项 `0x2001FBC0`、`0x0800C281` | 初始栈在 128 KiB SRAM 窗口顶部附近，复位入口是 Thumb |
| `0x0802F8E0` 的初始化 | 往 `0xE000ED88`（CPACR）写入 CP10/CP11 权限，启用 FPU |
| `0x0804B2F2` | 引用 `0x10000000`，与 CCM/TCM SRAM 基址一致 |
| `0x0801A456`、`0x0801A5AC`、`0x0801E4B2` | 分别引用 `0x40023800`、`0x40023C00` 和 `0x40020400`，对应时钟、Flash 和 GPIOB 外设窗口 |

这些地址与 **STM32F405/407** 和 **GD32F405** 一类 Cortex-M4F 器件兼容。在灯体 App 中未发现可用于确认具体型号的芯片字符串，也未发现对 ST `DBGMCU_IDCODE` 地址的 PC 相对字面量引用。主板实物丝印能确认厂商及完整料号，已有可安全接入的 SWD 时也可以读取设备 ID 作为交叉证据。ST 的 `0x413` 由四个系列共享，单凭该 ID 只能确认系列范围。 [ST 内存映射](https://www.st.com/resource/en/datasheet/stm32f405vg.pdf#page=73) · [GD32F405 内存映射](https://www.gd32mcu.com/data/documents/datasheet/GD32F405xx_Datasheet_Rev2.4.pdf#page=16) · [ST 设备 ID 定义](https://www.st.com/resource/en/reference_manual/rm0090-stm32f407-advanced-armbased-32bit-mcus-stmicroelectronics.pdf#page=1693)

## X5N 后帘同步

iT32R + X5N 原厂已支持在尼康相机菜单里选择后帘。本次移植针对 **TX 状态标志**。V1.02 的 X5N 镜像与 iT32 V1.18 的原厂 X5N 镜像相同。仅将 X5N 子镜像 `0x08007AEA` 处的工作模式分支替换为两字节 NOP，让已确认的相机后帘请求走到原有 TTL/M 检查。Multi 仍排除，前帘切换仍清除此位。改动只涉及 X5N 和包校验，第一帘、HSS 及曝光时序仍待实拍确认。 [神牛后帘同步说明](https://godox.com.cn/Downloads/Godox_iT32R_CN.pdf#page=20)

```powershell
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/extended-x5n-rear --profile wheel-toggle --power-256 --lamp-shortcut --nikon-rear
python verify_nikon_rear.py Godox_Firmware_iT32R_V1.02.zip build/extended/iT32R_V1.02.bin build/extended-x5n-rear/iT32R_V1.02.bin
```

此选项改变了内嵌 X5N 应用，灯体与 X5N 合体开机时可能自动更新底座。对照测试可先用原厂 V1.02 在相机上分别验证单灯和 TX，再单独评估此选项。本仓库目前只完成机器码仿真。

## 分组调光

### G3 实机测试版

下载 [iT32R V1.02 分组调光测试固件](releases/gr-group-512/iT32R_V1.02.bin)。原厂分体模式下，iT32R 自动进入 RX，X5 可调 A 组，其他组由 X5 触发。本版新增从 iT32R 灯体直接向所选 A/B/C 组下发手动功率的操作。 [神牛 iT32R 手册](https://godox.com.cn/Downloads/Godox_iT32R_CN.pdf#page=17)

```powershell
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/gr-group-512 --profile wheel-toggle --rx-group-push
python verify_rx_group_push.py Godox_Firmware_iT32R_V1.02.zip build/gr-group-512/iT32R_V1.02.bin
```

测试版 SHA-256 为 `d863c3f6c408fc1383d028f9e96ce19280729bccd14ec6bd47dc26a6a28fa4cc`。合体时进入 Gr，把所需组设为 M。调到 1/128 后，触屏再点两次「−」或继续往低功率方向拨，依次选择 1/256 和 1/512。触屏「+」或反向拨轮逐档回退。合体时由原厂 TX 更新流程发送。

分体时在 RX 主界面选组并用拨轮调功率，长按 MENU 后灯体直接向该组发 M 模式和功率帧，再恢复 RX。内嵌 X5N 为原厂镜像，X5N 独立负责相机触发。

A/B/C 的扩展档位独立保存在本次开机的 RAM 中。机顶本机组 M 的闪光功率下限为原厂 1/128。远端灯能否实际使用 1/256 或 1/512 取决于该型号。公开的神牛 X 常规调功帧按组寻址，尚无已确认的从灯型号查询命令。 [神牛 X 协议资料](https://github.com/mildsunrise/godox-flash-radio)

离线仿真覆盖了触屏和拨轮入口、原厂数字格式化、TX 调功和快门发送共用的帧函数，以及 RX 恢复函数入口。实机时可把 AD200Pro II 从 B 换到 C，分别核对 1/256 和 1/512，并在试闪和相机快门后查看功率是否保持。若 X5N 已经刷了后帘实验版，合体开机可能将底座同步回本包内的原厂镜像。

## 离线验证

```powershell
python -m pip install unicorn==2.1.4
python verify_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step/iT32R_V1.02.bin
python verify_firmware.py Godox_Firmware_iT32R_V1.02.zip build/wheel-toggle/iT32R_V1.02.bin --profile wheel-toggle
```

验证覆盖初始化、恢复默认、同批次加速去重、切换锁存和双向切换。扩展版另验证 M 和 S1/S2 的 1/256 边界，以及长按开关灯、短按松手、键盘锁和亮度保留。仿真检查滑条刷新入口调用次数和调用栈对齐。实际 LVGL 渲染、触屏操作、光量和无线联动仍待实机验证。恢复时使用另行保存的 iT32R 原厂包。 [神牛 iT32R 手册](https://godox.com.cn/Downloads/Godox_iT32R_CN.pdf#page=31)

## 致谢

感谢 Deltaai5 的 iT32-unleashed 项目。本项目的拨轮步进切换参考了其 v1.6.1 的操作方式。 [iT32-unleashed](https://github.com/Deltaai5/iT32-unleashed)
