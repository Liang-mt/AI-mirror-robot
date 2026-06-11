import cv2
import numpy as np
import math


class PoseEstimator:
    """人脸姿态估计器，封装3D-2D坐标转换和PnP求解"""

    def __init__(self):
        # 人脸的3D点坐标 单位m
        self.object_3d_points = np.array([
            [-0.105, 0.070, 0.000],
            [0.105, 0.070, 0.000],
            [0.105, -0.070, 0.000],
            [-0.105, -0.070, 0.000]
        ], dtype=np.float32)

        self.camera_matrix = np.array([
            [9.678565405954399e+02, 1.261288076702713, 2.569237296740430e+02],
            [0, 9.638083826442884e+02, 2.140400282661429e+02],
            [0, 0, 1]
        ])

        self.dist_coeffs = np.array([
            0.465613029213625, -18.112983882798943,
            -0.017192241122553, -0.011044897139543, 2.645136150854537
        ])

    def calculate_yaw_pitch(self, object_2d_points):
        """根据2D人脸角点计算偏航角、俯仰角和距离"""
        object_2d_points = np.array(object_2d_points, dtype=np.float32)

        rvec = np.zeros((3, 1))
        tvec = np.zeros((3, 1))

        cv2.solvePnP(
            self.object_3d_points, object_2d_points,
            self.camera_matrix, self.dist_coeffs,
            rvec, tvec, False, cv2.SOLVEPNP_IPPE
        )

        position = np.zeros(3)
        position[0] = tvec[0, 0]
        position[1] = tvec[1, 0]
        position[2] = tvec[2, 0]

        tan_pitch = position[1] / np.sqrt(position[0] ** 2 + position[2] ** 2)
        tan_yaw = position[0] / position[2]
        pitch = -np.arctan(tan_pitch) * 180 / np.pi
        yaw = np.arctan(tan_yaw) * 180 / np.pi

        dis = math.sqrt(position[0] ** 2 + position[1] ** 2 + position[2] ** 2)

        return yaw, pitch, dis

    @staticmethod
    def convert_to_rectangle_points(xyxy):
        """将[x1,y1,x2,y2]转为四角点坐标"""
        x1, y1, x2, y2 = int(xyxy[0]), int(xyxy[1]), int(xyxy[2]), int(xyxy[3])
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]  # 左上，右上，右下，左下
