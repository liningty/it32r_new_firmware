# iT32R 固件功能移植

当前实验版基于神牛 **iT32R V1.02**，灯体开机和恢复默认设置后使用原厂已有的 **0.1 档手动调光**。目前已验证单灯和 TX 单组的拨轮分支。项目的 `releases/v1.6.1` 中使用的满功率继续上拨手势需要额外的拨轮状态和滑条刷新逻辑，本次采用固定 0.1 档作为第一版。 [神牛 iT32R 产品固件](https://www.godox.com.cn/product-e/iT32R.html) · [iT32-unleashed](https://github.com/Deltaai5/iT32-unleashed)

## 构建

从神牛官网下载 `Godox_Firmware_iT32R_V1.02.zip`。脚本接受官方 ZIP 或解包后的 BIN，校验输入文件的 SHA-256，生成的文件放在独立目录，便于保留原厂包。

```powershell
python build_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step
```

输出为 `build/fine-step/iT32R_V1.02.bin`。该实验版仍显示 V1.02，文件夹名称和 SHA-256 用于区分原厂包与实验包。

| BIN | SHA-256 |
| --- | --- |
| 原厂 V1.02 | `42292e1dc1b80e85564af0d586e7eab08a2c671a1c4a756e5d561f5b1a4ddb13` |
| 0.1 档实验版 | `492ff5160a81cec2720e06b3989d272668047399420c2ea27fd8ac0b9fed9ec6` |

## 固件对比

iT32R V1.02 与 iT32 V1.18 的主体都为 921,600 字节。灯体 App 区 `0x000000–0x09FFFF` 有 494,369 字节差异，初始栈指针和部分异常向量也不同。两份原厂包的内嵌 X5 区 `0x0A0000–0x0E0FFF` 完全相同。功能移植以 iT32R 灯体代码和 RAM 布局为准。

| iT32R 虚拟地址 | 用途 |
| --- | --- |
| `0x20000115` | 共享步长标志，`1` 选 1/3 档，`0` 选 0.1 档 |
| `0x08015178`、`0x080152C0` | 初始化流程中的两处步长写入 |
| `0x08023F7E` | 恢复默认设置时的步长写入 |
| `0x0802E4E4` | 原厂手动功率步进器，继续使用原有边界判断 |

主体仅有 4 个指令字节发生变化。向量表、原厂功率查表及 X5 镜像逐字节保留。1/512、额外分组、组名和预设属于后续移植范围。1/512 涉及圆头硬件的脉宽标定和实测，额外分组涉及 iT32R 的数组、X5 协议和品牌模式，预设还需要重新确认 Flash 参数区。

## 离线验证

```powershell
python -m pip install unicorn==2.1.4
python verify_firmware.py Godox_Firmware_iT32R_V1.02.zip build/fine-step/iT32R_V1.02.bin
```

验证覆盖镜像差分、初始化与默认设置路径、单灯与 TX 单组拨轮，以及 1/1 边界。实机刷写、触屏滑条、光量一致性和无线联动仍待验证。恢复时使用另行保存的 iT32R 原厂包。 [神牛 iT32R 手册](https://godox.com.cn/Downloads/Godox_iT32R_CN.pdf#page=31)
