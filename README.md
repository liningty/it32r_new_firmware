# iT32R 固件功能移植

实验版基于神牛 **iT32R V1.02**，提供固定 0.1 档和拨轮切换两种构建。拨轮切换移植了 iT32-unleashed v1.6.1 的操作方式，使用 iT32R 自己的功率步进器和滑条刷新函数。 [神牛 iT32R 产品固件](https://www.godox.com.cn/product-e/iT32R.html) · [iT32-unleashed](https://github.com/Deltaai5/iT32-unleashed)

| 构建选项 | 使用方式 |
| --- | --- |
| `fine-step` | 开机和恢复默认设置后固定使用 0.1 档 |
| `wheel-toggle` | 默认 1/3 档。在单灯或 TX 单组的 M 模式，把功率调到 1/1，再向加功率方向拨 5 下切到 0.1 档。向下拨一次可解除锁存。回到 1/1 再向上拨 5 下可切回 1/3 档。 |

## 构建

从神牛官网下载 `Godox_Firmware_iT32R_V1.02.zip`。脚本接受官方 ZIP 或解包后的 BIN，校验输入文件的 SHA-256，生成的文件放在独立目录，便于保留原厂包。

```powershell
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step
python -m pip install keystone-engine==0.9.2
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/wheel-toggle --profile wheel-toggle
```

两个目录各自输出 `iT32R_V1.02.bin`。实验版仍显示 V1.02，文件夹名称和 SHA-256 用于区分原厂包与实验包。

| BIN | SHA-256 |
| --- | --- |
| 原厂 V1.02 | `42292e1dc1b80e85564af0d586e7eab08a2c671a1c4a756e5d561f5b1a4ddb13` |
| 固定 0.1 档 | `492ff5160a81cec2720e06b3989d272668047399420c2ea27fd8ac0b9fed9ec6` |
| 拨轮切换 | `79f86a354552c954cc54a7e9c072c97bc77e7e500e9f0c5a997b12609bfb6f9b` |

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

1/512 涉及圆头硬件的脉宽标定和实测，额外分组涉及 iT32R 的数组、X5 协议和品牌模式，预设还需要重新确认 Flash 参数区。

## 离线验证

```powershell
python -m pip install unicorn==2.1.4
python verify_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step/iT32R_V1.02.bin
python verify_firmware.py Godox_Firmware_iT32R_V1.02.zip build/wheel-toggle/iT32R_V1.02.bin --profile wheel-toggle
```

验证覆盖初始化、恢复默认、同批次加速去重、切换锁存、双向切换，以及 1/1 和 1/128 边界。仿真检查滑条刷新入口调用次数和调用栈对齐，实际 LVGL 渲染、触屏操作、光量和无线联动仍待实机验证。恢复时使用另行保存的 iT32R 原厂包。 [神牛 iT32R 手册](https://godox.com.cn/Downloads/Godox_iT32R_CN.pdf#page=31)
