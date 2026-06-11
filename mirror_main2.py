import sys
import typing
from PyQt5 import QtCore
from PyQt5.QtCore import QObject
from PyQt5.QtGui import *
from PyQt5.QtCore import *
from PyQt5.QtWidgets import *

from mirror import *

# visioon
import cv2
from main_detect import FaceDetector

# voice
import speech_recognition as sr
import win32com.client as wincl

# mimo
from openai import OpenAI
import torch

class SystemState:
    """系统共享状态，替代全局变量"""
    def __init__(self):
        self.sys_state = 0           # 0=待机 1=唤醒
        self.if_counting = False     # 定时器是否在计时
        self.voicing = False         # 是否正在播放语音
        self.wakeup = True           # 第一次启动标志
        self.voice_run_first = True  # 语音线程是否已启动
        self.one_second_ok = True    # 1秒定时器标志

def formulateResult(resu):
    start = resu.index('"', resu.index('"', resu.index('"') + 1) + 1) + 1
    end = resu.index('"', start)
    return str(resu[start:end])

def combine_words(words):
    combined_words = " ".join(words.split())
    return combined_words

class myVideoThread(QThread):
    video_data = pyqtSignal(QPixmap)    # 视频流信号

    def __init__(self, state: SystemState, parent=None):
        super().__init__(parent)
        self.state = state
        self.videofile = '.\\girl.mp4'
        self.frame_counter = 0
        self.cap = cv2.VideoCapture(self.videofile)

    def run(self):
        while self.cap.isOpened():
            ret, frame = self.cap.read()
            self.frame_counter += 1

            # 循环播放
            if self.frame_counter == (int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 120):
                self.frame_counter = 0
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

            cv2.waitKey(20)
            frame = cv2.resize(frame, (900, 1000))
            frame_RGB = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = QImage(frame_RGB, 900, 1000, QImage.Format_RGB888)
            pixmap = QPixmap.fromImage(image)
            self.video_data.emit(pixmap)
            if not self.state.voicing:
                self.state.voicing = True
                break



# audio thread
class voiceThread(QThread):
    voicebegin = pyqtSignal()
    voiceend = pyqtSignal()
    sayFlagSignal = pyqtSignal(bool)

    def __init__(self, state: SystemState, parent=None):
        super().__init__(parent)
        self.state = state

    def run(self):
        state = self.state
        # init
        engine = wincl.Dispatch("SAPI.SpVoice")
        engine.Rate = 2  # 语速 -10~10
        engine.Volume = 80  # 音量 0~100

        # 阻塞播放
        self.voicebegin.emit()  # 开始讲话
        state.voicing = True  # 在讲话
        strSay = '我是会思考的镜子,很乐意和你一起探索思想的花园，现在请你提问'
        engine.Speak(strSay)
        state.voicing = False
        state.wakeup = False  # 唤醒结束

        # ---- 语音初始化设置 ----
        r = sr.Recognizer()
        mic = sr.Microphone()

        mic_list = sr.Microphone.list_microphone_names()

        # ---- mimo初始化配置 ----
        client = OpenAI(
            api_key="tp-cllfveyuq2594jxuagw7gec3zvdpkm3xqh61k3wrfjym52fn",
            base_url="https://token-plan-cn.xiaomimimo.com/v1",
            timeout=30.0
        )
        while True:
            print(f"[语音线程] 循环中, 系统状态={'唤醒' if state.sys_state==1 else '待机'}")
            if state.sys_state == 1:
                with mic as source:
                    r.adjust_for_ambient_noise(source, duration=0.2)
                    audio = r.listen(source)

                try:
                    if audio:
                        print("检测到说话，开始语音识别...")
                    user_input = combine_words(formulateResult(r.recognize_vosk(audio)))
                    print(user_input)

                    # ---- MiMo ----
                    print("正在调用MiMo API...")
                    response = client.chat.completions.create(
                        model="mimo-v2.5-pro",
                        messages=[
                            {"role": "system", "content": "你是一个简洁的语音助手，回复内容不超过50个字，直接回答，回答要简洁明了，不要用markdown格式，不要列表，不要emoji。"},
                            {"role": "user", "content": user_input}
                        ],
                        max_completion_tokens=2048,
                        temperature=0.6,
                        extra_body={"reasoning_effort": "low"}
                    )

                    msg = response.choices[0].message
                    response_text = msg.content or ""
                    print(f"MiMo回复: {response_text}")
                    if response_text:
                        self.voicebegin.emit()
                        state.voicing = True
                        engine.Speak(response_text)
                        state.voicing = False
                    print("语音播放结束")

                except sr.UnknownValueError:
                    continue

                except sr.RequestError as e:
                    continue

                except Exception as e:
                    print(f"API调用出错: {e}")
                    continue



class cameraThread(QThread):
    update_data = pyqtSignal(QPixmap)
    update_distance = pyqtSignal(float)
    update_nopeople = pyqtSignal()

    def __init__(self, state: SystemState, detector: FaceDetector, show_imshow=False, parent=None):
        super().__init__(parent)
        self.state = state
        self.detector = detector
        self.show_imshow = show_imshow

    def run(self):
        state = self.state
        self.capLeft = cv2.VideoCapture(0)  # left
        detectImage = None  # 初始化，避免未定义

        while True:
            retLeft, frame_left = self.capLeft.read()

            if frame_left is not None and frame_left.shape[0] > 0 and frame_left.shape[1] > 0:
                if frame_left.shape[-1] == 4:
                    frame_left = cv2.cvtColor(frame_left, cv2.COLOR_BGRA2BGR)

                dict_list = self.detector.detect(frame_left)

                if state.one_second_ok:
                    detectImage = frame_left.copy()
                    detectImage = self.detector.show_results(detectImage, dict_list)
                    state.one_second_ok = False

                    if len(dict_list) == 0:
                        self.update_nopeople.emit()

                    if len(dict_list) > 0 and detectImage is not None:
                        try:
                            distance = self.detector.show_distance(detectImage, dict_list)
                            distance = round(distance, 4)
                            cv2.putText(detectImage, str(distance) + "m", (10, 30),
                                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), thickness=2)
                            self.update_distance.emit(distance)
                        except Exception as e:
                            print(f"[摄像头] 距离计算异常: {e}")

                # 可选：打开 cv2.imshow 调试窗口
                if self.show_imshow and detectImage is not None:
                    cv2.imshow("Face Detection", detectImage)

            cv2.waitKey(1)


class myMainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self, state: SystemState, detector: FaceDetector, show_imshow=False, parent=None):
        super(myMainWindow, self).__init__(parent)
        self.state = state
        self.setupUi(self)  # 继承 Ui_MainWindow

        # =====================
        #        timer
        # =====================
        self.Timer_60s = QTimer()
        self.Timer_1s = QTimer()

        # =====================
        #        thread
        # =====================
        self.camera_thread = cameraThread(state, detector, show_imshow, self)
        self.VideoThread = myVideoThread(state, self)
        self.voiceThread = voiceThread(state, self)

        # =====================
        #   sigal and slot
        # =====================
        self.camera_thread.update_data.connect(self.on_updateLabel)
        self.VideoThread.video_data.connect(self.on_updateImage)
        self.camera_thread.update_distance.connect(self.on_distance)
        self.camera_thread.update_nopeople.connect(self.on_noPeople)
        self.Timer_60s.timeout.connect(self.on_time60s_timeout)
        self.Timer_1s.timeout.connect(self.on_time1s_timeout)
        self.voiceThread.voicebegin.connect(self.on_voicing)

    def sys_run(self):
        self.camera_thread.start()
        self.Timer_1s.start(200)

    def sys_exit(self):
        app = QApplication.instance()
        app.quit()

    def on_updateLabel(self, pixmap):
        self.camera.setPixmap(pixmap)

    def on_updateImage(self, pixmap):
        self.label.setPixmap(pixmap)

    def on_time60s_timeout(self):
        self.state.sys_state = 0
        print("[超时] 20秒无人脸，系统回到待机状态")
        self.stackedWidget.setCurrentIndex(0)

    def on_time1s_timeout(self):
        self.state.one_second_ok = True  # 一秒钟到

    def on_voicing(self):
        self.VideoThread.start()

    def on_noPeople(self):
        state = self.state
        if state.sys_state == 1:
            if not state.if_counting:
                self.Timer_60s.start(1000 * 20)
                state.if_counting = True

    def on_distance(self, distance):
        state = self.state

        # 检测到人的距离大于1m
        if distance > 1.0:
            if state.sys_state == 1:
                if not state.if_counting:
                    self.Timer_60s.start(1000 * 20)
                    state.if_counting = True
        else:
            if state.if_counting:
                self.Timer_60s.stop()
                self.Timer_60s.setInterval(0)
                state.if_counting = False

            if state.sys_state == 0:
                self.stackedWidget.setCurrentIndex(1)
                if state.voice_run_first:
                    state.voice_run_first = False
                    self.voiceThread.start()
                    print("[系统] 语音线程启动")

                state.wakeup = True
                state.sys_state = 1
                print("[系统] 检测到人脸，系统唤醒")





if __name__ == '__main__':
    # ========== 可配置参数 ==========
    weights = "./weights/yolov5n-face.pt"   # 模型权重路径
    img_size = 640                           # 输入图像尺寸
    use_cuda = True                          # 是否启用CUDA（False则强制CPU）
    show_imshow = True                      # 是否打开cv2.imshow调试窗口

    # ========== 初始化 ==========
    device = torch.device("cuda" if (use_cuda and torch.cuda.is_available()) else "cpu")
    detector = FaceDetector(weights, device, img_size)
    state = SystemState()

    app = QApplication(sys.argv)
    mywin = myMainWindow(state, detector, show_imshow)
    mywin.show()
    sys.exit(app.exec_())




