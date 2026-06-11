# -*- coding: UTF-8 -*-
import warnings
# 只屏蔽 torch.meshgrid 的警告
warnings.filterwarnings('ignore', message='.*torch.meshgrid.*', category=UserWarning)

import time
import copy
import numpy as np
import cv2
import torch

from tools import PoseEstimator
from models.experimental import attempt_load
from utils.datasets import letterbox
from utils.general import check_img_size, non_max_suppression_face, scale_coords, xyxy2xywh
from utils.plots import plot_one_box


class FaceDetector:
    """人脸检测器，封装模型加载和检测逻辑"""

    def __init__(self, weights, device, img_size=640):
        self.device = device
        self.img_size = img_size
        self.model = attempt_load(weights, map_location=device)
        self.pose_estimator = PoseEstimator()

    def detect(self, orgimg):
        """检测人脸，返回结果字典列表"""
        conf_thres = 0.6
        iou_thres = 0.5
        dict_list = []

        img0 = copy.deepcopy(orgimg)
        assert orgimg is not None, 'Image Not Found'
        h0, w0 = orgimg.shape[:2]
        r = self.img_size / max(h0, w0)
        if r != 1:
            interp = cv2.INTER_AREA if r < 1 else cv2.INTER_LINEAR
            img0 = cv2.resize(img0, (int(w0 * r), int(h0 * r)), interpolation=interp)

        imgsz = check_img_size(self.img_size, s=self.model.stride.max())
        img = letterbox(img0, new_shape=imgsz)[0]
        img = img[:, :, ::-1].transpose(2, 0, 1).copy()

        img = torch.from_numpy(img).to(self.device)
        img = img.float()
        img /= 255.0
        if img.ndimension() == 3:
            img = img.unsqueeze(0)

        pred = self.model(img)[0]
        pred = non_max_suppression_face(pred, conf_thres, iou_thres)

        for i, det in enumerate(pred):
            if len(det):
                det[:, :4] = scale_coords(img.shape[2:], det[:, :4], orgimg.shape).round()
                det[:, 5:15] = self._scale_coords_landmarks(img.shape[2:], det[:, 5:15], orgimg.shape).round()

                for j in range(det.size()[0]):
                    xyxy = det[j, :4].view(-1).tolist()
                    conf = det[j, 4].cpu().numpy()
                    landmarks = det[j, 5:15].view(-1).tolist()
                    class_num = det[j, 15].cpu().numpy()
                    result_dict = self._get_landmark(orgimg, xyxy, conf, landmarks, class_num)
                    dict_list.append(result_dict)
        return dict_list

    @staticmethod
    def _scale_coords_landmarks(img1_shape, coords, img0_shape, ratio_pad=None):
        """缩放关键点坐标"""
        if ratio_pad is None:
            gain = min(img1_shape[0] / img0_shape[0], img1_shape[1] / img0_shape[1])
            pad = (img1_shape[1] - img0_shape[1] * gain) / 2, (img1_shape[0] - img0_shape[0] * gain) / 2
        else:
            gain = ratio_pad[0][0]
            pad = ratio_pad[1]

        coords[:, [0, 2, 4, 6, 8]] -= pad[0]
        coords[:, [1, 3, 5, 7, 9]] -= pad[1]
        coords[:, :10] /= gain
        coords[:, 0].clamp_(0, img0_shape[1])
        coords[:, 1].clamp_(0, img0_shape[0])
        coords[:, 2].clamp_(0, img0_shape[1])
        coords[:, 3].clamp_(0, img0_shape[0])
        coords[:, 4].clamp_(0, img0_shape[1])
        coords[:, 5].clamp_(0, img0_shape[0])
        coords[:, 6].clamp_(0, img0_shape[1])
        coords[:, 7].clamp_(0, img0_shape[0])
        coords[:, 8].clamp_(0, img0_shape[1])
        coords[:, 9].clamp_(0, img0_shape[0])
        return coords

    @staticmethod
    def _get_landmark(img, xyxy, conf, landmarks, class_num):
        """提取人脸关键点信息"""
        result_dict = {}
        x1, y1, x2, y2 = int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])
        landmarks_np = np.zeros((5, 2))
        rect = [x1, y1, x2, y2]
        for i in range(5):
            point_x = int(landmarks[2 * i])
            point_y = int(landmarks[2 * i + 1])
            landmarks_np[i] = np.array([point_x, point_y])

        class_label = int(class_num)
        result_dict['rect'] = rect
        result_dict['detect_conf'] = conf
        result_dict['key_points'] = landmarks_np.tolist()
        result_dict['landmarks'] = landmarks
        result_dict['face'] = class_label
        return result_dict

    @staticmethod
    def show_results(img, dict_list):
        """在图像上绘制检测结果"""
        if len(dict_list) == 0:
            return img
        h, w, c = img.shape
        tl = 1 or round(0.002 * (h + w) / 2) + 1
        for result in dict_list:
            xyxy = result["rect"]
            x1, y1, x2, y2 = int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])
            img = img.copy()
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), thickness=tl, lineType=cv2.LINE_AA)
            cv2.putText(img, "face", (x1, y1 - 2), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 1)
        return img

    def show_distance(self, img, dict_list):
        """计算并返回人脸距离"""
        distance = 0
        for result in dict_list:
            xyxy = result["rect"]
            object_2d_points = self.pose_estimator.convert_to_rectangle_points(xyxy)
            yaw, pitch, distance = self.pose_estimator.calculate_yaw_pitch(object_2d_points)
        return distance
