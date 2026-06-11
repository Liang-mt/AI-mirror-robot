# AI 智能镜子 — 人脸识别 + 语音交互系统

基于 YOLOv5 的人脸识别智能镜子，支持实时人脸检测、距离估计、语音对话交互。

## 效果演示

系统通过摄像头检测人脸，当用户靠近（≤1m）时自动唤醒，播放欢迎语并进入语音对话模式。远离或无操作 20 秒后自动回到待机界面。

## 工作流程

```
待机界面（"我是AI思考镜，请靠近我试试"）
        │
        ▼ 摄像头检测到人脸且距离 ≤ 1m
唤醒界面（播放欢迎视频 + 语音问候）
        │
        ▼ 进入语音对话循环
语音交互（Vosk 语音识别 → MiMo 大模型 → SAPI 语音合成）
        │
        ▼ 20秒无人脸或距离 > 1m
回到待机界面
```

## 项目结构

```
├── mirror_main2.py          # 主程序入口（PyQt5 GUI + 线程调度）
├── main_detect.py            # 人脸检测器（YOLOv5 推理 + 距离计算）
├── tools.py                  # 姿态估计器（PnP 测距）
├── mirror.py                 # PyQt5 UI 布局
├── girl.mp4                  # 欢迎视频素材
├── 开发记录.md                # 开发过程中遇到的问题和解决方案
│
├── weights/                  # 模型权重
│   ├── yolov5n-face.pt       # 默认使用的人脸检测模型（轻量）
│   ├── yolov5n-0.5.pt        # YOLOv5n 0.5倍通道
│   ├── best_yolov5s.pt       # YOLOv5s 训练最优权重
│   └── best_mev3.pt          # MobileNetV3 训练最优权重
│
├── models/                   # YOLOv5 模型定义
│   ├── yolo.py               # 模型主体
│   ├── common.py             # 通用模块（Conv, C3, SPPF 等）
│   ├── experimental.py       # 实验模块（attempt_load 等）
│   ├── yolov5n.yaml          # YOLOv5n 网络配置
│   ├── yolov5s.yaml          # YOLOv5s 网络配置
│   └── blazeface.yaml        # BlazeFace 网络配置
│
├── utils/                    # 工具函数
│   ├── datasets.py           # 数据加载（letterbox 等）
│   ├── general.py            # 通用工具（NMS, 坐标转换等）
│   ├── plots.py              # 绘图工具
│   └── ...
│
├── data/                     # 数据集转换脚本 + 超参数配置
└── model/                    # Vosk 语音识别模型文件
```

## 核心模块说明

### mirror_main2.py — 主程序

包含四个类，通过多线程协作运行：

| 类 | 职责 |
|---|------|
| `SystemState` | 系统共享状态（待机/唤醒、定时器、语音状态等） |
| `cameraThread` | 摄像头线程：采集画面 → 人脸检测 → 距离计算 → 信号通知 |
| `myVideoThread` | 视频播放线程：循环播放欢迎视频 |
| `voiceThread` | 语音线程：SAPI 语音合成 + Vosk 语音识别 + MiMo 大模型对话 |
| `myMainWindow` | 主窗口：接收信号、管理界面切换和定时器 |

### main_detect.py — 人脸检测器

`FaceDetector` 类封装了完整的检测流程：

```python
detector = FaceDetector(weights, device, img_size)
dict_list = detector.detect(frame)       # 检测人脸，返回结果列表
detector.show_results(frame, dict_list)  # 绘制检测框
distance = detector.show_distance(frame, dict_list)  # 计算距离（米）
```

检测结果每个元素包含：
- `rect` — 人脸边界框 `[x1, y1, x2, y2]`
- `detect_conf` — 检测置信度
- `key_points` — 5 个关键点坐标
- `landmarks` — 关键点原始数据
- `face` — 类别标签

### tools.py — 姿态估计器

`PoseEstimator` 类通过 3D-2D PnP 求解计算人脸距离：

- 使用 4 个 3D 人脸模型点（210mm × 140mm）
- 相机内参和畸变系数为硬编码标定值
- 返回偏航角（yaw）、俯仰角（pitch）和欧氏距离（米）

### mirror.py — UI 布局

PyQt5 界面，使用 `QStackedWidget` 管理三个页面：

| 页面索引 | 内容 | 说明 |
|----------|------|------|
| 0 | `label_message` | 待机界面："我是AI思考镜 / 请靠近我试试" |
| 1 | `label` | 欢迎视频播放（girl.mp4） |
| 2 | `camera` | 摄像头画面（预留） |

菜单栏提供 `run`（启动）和 `exit`（退出）两个操作。

## 环境依赖

```
Python >= 3.8

# 深度学习
torch
torchvision

# 人脸检测 + 图像处理
opencv-python
numpy

# PyQt5 界面
PyQt5

# 语音合成（Windows）
pywin32

# 语音识别
speech_recognition
vosk

# 大模型 API
openai
```

安装命令：

```bash
pip install torch torchvision opencv-python numpy PyQt5 pywin32 speech_recognition vosk openai
```

> **注意**：`pywin32`（`win32com.client`）仅支持 Windows 系统。

## 快速开始

### 1. 准备模型权重

确保 `weights/` 目录下有模型文件，默认使用 `yolov5n-face.pt`。

### 2. 准备 Vosk 语音模型

将 Vosk 模型解压到 `model/` 目录下（用于语音识别）。

### 3. 运行

```bash
python mirror_main2.py
```

启动后在菜单栏点击 **功能 → run** 即可开始检测。

## 配置参数

在 `mirror_main2.py` 的 `__main__` 块中修改：

```python
if __name__ == '__main__':
    # ========== 可配置参数 ==========
    weights = "./weights/yolov5n-face.pt"   # 模型权重路径
    img_size = 640                           # 输入图像尺寸
    use_cuda = True                          # 是否启用CUDA（False则强制CPU）
    show_imshow = False                      # 是否打开cv2.imshow调试窗口
    ...
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `weights` | `"./weights/yolov5n-face.pt"` | 模型权重文件路径，可换成 `best_yolov5s.pt` 等 |
| `img_size` | `640` | 模型输入尺寸，越大越准但越慢 |
| `use_cuda` | `True` | GPU 加速开关，设为 `False` 使用 CPU |
| `show_imshow` | `False` | 打开独立的 cv2 调试窗口实时显示检测效果 |

其他可调参数（在代码中对应位置修改）：

| 参数 | 位置 | 默认值 | 说明 |
|------|------|--------|------|
| `conf_thres` | `main_detect.py:26` | `0.6` | 人脸检测置信度阈值 |
| `iou_thres` | `main_detect.py:27` | `0.5` | NMS IoU 阈值 |
| 距离阈值 | `mirror_main2.py:275` | `1.0` | 唤醒距离（米），低于此值触发唤醒 |
| 超时时间 | `mirror_main2.py:268` | `20000` ms | 无人脸后回到待机的等待时间 |
| 检测刷新间隔 | `mirror_main2.py:241` | `200` ms | 检测框绘制频率（5 FPS） |
| 语音语速 | `mirror_main2.py:88` | `2` | SAPI 语速，范围 -10 ~ 10 |
| 语音音量 | `mirror_main2.py:89` | `80` | SAPI 音量，范围 0 ~ 100 |
| MiMo 模型 | `mirror_main2.py:127` | `"mimo-v2.5-pro"` | 大语言模型名称 |
| AI 回复长度 | `mirror_main2.py:129` | `50` 字 | system prompt 限制回复字数 |

## 可用模型权重

`weights/` 目录下提供多个预训练权重：

| 文件 | 说明 |
|------|------|
| `yolov5n-face.pt` | **默认**，YOLOv5n 人脸检测模型，轻量快速 |
| `yolov5n-0.5.pt` | YOLOv5n 0.5 倍通道，更轻量 |
| `best_yolov5s.pt` | YOLOv5s 训练最优权重，更精确 |
| `best_mev3.pt` | MobileNetV3 训练最优权重 |

切换模型只需改 `weights` 参数即可。

## 技术细节

### 距离计算原理

使用 OpenCV 的 `solvePnP` 算法：
1. 从检测结果获取人脸边界框的 4 个角点（2D）
2. 对应预设的 3D 人脸模型点（210mm × 140mm）
3. 通过 PnP 求解得到相机到人脸的平移向量
4. 计算欧氏距离：`d = √(x² + y² + z²)`

### 多线程架构

```
主线程 (PyQt5 事件循环)
  ├── cameraThread   — 摄像头采集 + 检测 + 测距
  ├── myVideoThread  — 视频播放
  └── voiceThread    — 语音识别 + 合成 + 大模型调用
```

线程间通过 Qt 信号槽通信，`SystemState` 对象作为共享状态。

## 开发记录

详见 [开发记录.md](开发记录.md)，包含：
- pyttsx3 在 QThread 中不阻塞的解决方案
- 距离文字重影问题的修复
- 参数配置优化过程

## License

本项目基于 [YOLOv5](https://github.com/ultralytics/yolov5) 修改，用于学术研究和学习目的。
