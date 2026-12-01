import cv2
import numpy as np
from collections import deque
from gym_duckietown.tasks.task_solution import TaskSolution


class LaneCenterTaskSolution(TaskSolution):
    MAX_STEPS = 1500

    YELLOW_LO = np.array([15, 50, 70])
    YELLOW_HI = np.array([40, 255, 255])
    WHITE_LO = np.array([0, 0, 170])
    WHITE_HI = np.array([180, 45, 255])

    STRIP_H = 25
    MIN_HITS = 10
    MAX_GAP = 10
    NEAR_RATIO = 0.72
    FAR_RATIO = 0.52

    MIN_YELLOW = 250
    MIN_WHITE = 100
    MAX_WHITE_FRAC = 0.35

    MEDIAN_WINDOW = 5

    KP_POS = 0.45
    KP_HEAD = 0.55
    KD_POS = 0.10
    KD_HEAD = 0.15
    MAX_ANG = 0.6

    BASE_LIN = 0.22
    LIN_GAIN = 0.3
    MIN_LIN = 0.03
    MAX_LIN = 0.18

    POS_DZ = 0.05
    HEAD_DZ = 0.03

    ANG_RATE = 0.10
    LIN_RATE = 0.04

    POS_TOL = 0.15
    HEAD_TOL = 0.05
    NEEDED = 5

    def __init__(self, generated_task):
        super().__init__(generated_task)
        self._pe_hist = deque(maxlen=self.MEDIAN_WINDOW)
        self._he_hist = deque(maxlen=self.MEDIAN_WINDOW)
        self._prev_pe = 0.0
        self._prev_he = 0.0
        self._first = True
        self._lin = 0.0
        self._ang = 0.0

    def control(self, pe, he):
        self._pe_hist.append(pe)
        self._he_hist.append(he)
        pe_m = float(np.median(self._pe_hist))
        he_m = float(np.median(self._he_hist))

        pe_s = 0.0 if abs(pe_m) < self.POS_DZ else pe_m
        he_s = 0.0 if abs(he_m) < self.HEAD_DZ else he_m

        if self._first:
            d_pe = d_he = 0.0
            self._first = False
        else:
            d_pe = pe_s - self._prev_pe
            d_he = he_s - self._prev_he

        ang = (
            self.KP_POS * pe_s + self.KP_HEAD * he_s
            + self.KD_POS * d_pe + self.KD_HEAD * d_he
        )
        ang = float(np.clip(ang, -self.MAX_ANG, self.MAX_ANG))

        err = abs(pe_s) + abs(he_s)
        lin = float(np.clip(self.BASE_LIN - self.LIN_GAIN * err, self.MIN_LIN, self.MAX_LIN))

        self._prev_pe, self._prev_he = pe_s, he_s
        return lin, ang

    def line_x(self, mask, y, h, w):
        y1 = max(0, y - self.STRIP_H)
        y2 = min(h, y + self.STRIP_H)
        hits = np.count_nonzero(mask[y1:y2, :], axis=0)
        xs = np.where(hits >= self.MIN_HITS)[0]
        if len(xs) < 2:
            return None
        groups = np.split(xs, np.where(np.diff(xs) > self.MAX_GAP)[0] + 1)
        groups = [g for g in groups if len(g) >= 2]
        if not groups:
            return None
        best = min(groups, key=lambda g: abs(np.mean(g) - w / 2))
        return float(np.mean(best))

    def analyze(self, obs):
        hsv = cv2.cvtColor(np.ascontiguousarray(obs), cv2.COLOR_RGB2HSV)
        h, w = hsv.shape[:2]

        mask_y = cv2.inRange(hsv, self.YELLOW_LO, self.YELLOW_HI)
        mask_w = cv2.inRange(hsv, self.WHITE_LO, self.WHITE_HI)
        k = np.ones((3, 3), np.uint8)
        mask_y = cv2.morphologyEx(mask_y, cv2.MORPH_CLOSE, k)
        mask_w = cv2.morphologyEx(mask_w, cv2.MORPH_CLOSE, k)

        if cv2.countNonZero(mask_y) < self.MIN_YELLOW:
            return None

        n_white = cv2.countNonZero(mask_w)
        white_ok = self.MIN_WHITE < n_white < self.MAX_WHITE_FRAC * w * h

        y_near = int(h * self.NEAR_RATIO)
        y_far = int(h * self.FAR_RATIO)

        yn = self.line_x(mask_y, y_near, h, w)
        yf = self.line_x(mask_y, y_far, h, w)
        if yn is None or yf is None:
            return None
        if yn > w / 2:
            return {"ok": False}

        wn = self.line_x(mask_w, y_near, h, w) if white_ok else None
        wf = self.line_x(mask_w, y_far, h, w) if white_ok else None

        tn = (yn + wn) / 2 if wn is not None else yn + 100
        tf = (yf + wf) / 2 if wf is not None else yf + 35

        return {
            "ok": True,
            "pe": (tn - w / 2) / (w / 2),
            "he": (tn - tf) / (w / 2),
        }

    def solve(self):
        env = self.generated_task["env"]
        obs, _, _, _ = env.step([0.0, 0.0])
        env.render()

        stable = 0
        for _ in range(self.MAX_STEPS):
            res = self.analyze(obs)

            if res is None:
                tgt_lin, tgt_ang = 0.0, 0.3
            elif not res["ok"]:
                tgt_lin, tgt_ang = 0.0, 0.5
            else:
                tgt_lin, tgt_ang = self.control(res["pe"], res["he"])

                if abs(self._prev_pe) < self.POS_TOL and abs(self._prev_he) < self.HEAD_TOL:
                    stable += 1
                else:
                    stable = 0

                if stable >= self.NEEDED:
                    for _ in range(5):
                        obs, _, _, _ = env.step([0.0, 0.0])
                        env.render()
                    return

            self._lin += float(np.clip(tgt_lin - self._lin, -self.LIN_RATE, self.LIN_RATE))
            self._ang += float(np.clip(tgt_ang - self._ang, -self.ANG_RATE, self.ANG_RATE))

            obs, _, done, _ = env.step([self._lin, self._ang])
            env.render()
            if done:
                break