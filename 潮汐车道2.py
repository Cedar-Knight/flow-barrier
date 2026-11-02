#############################################################handle with the servo
from maix import pwm, time, pinmap
SERVO_PERIOD = 50     # 50Hz 20ms
SERVO_MIN_DUTY = 2.5  # 2.5% -> 0.5ms
SERVO_MAX_DUTY = 12.5  # 12.5% -> 2.5ms

# Use PWM7
pwm_id = 7
# !! set pinmap to use PWM7
pinmap.set_pin_function("A19", "PWM7")


#move the sevo
def angle_to_duty(percent):
    return (SERVO_MAX_DUTY - SERVO_MIN_DUTY) * percent / 100.0 + SERVO_MIN_DUTY
############################################################handle with the image
from maix import nn, display, camera, app, time, image, tracker, touchscreen

colors = [
    [255, 0, 0],       # 红色
    [0, 255, 0],       # 绿色
    [0, 0, 255],       # 蓝色
    [255, 255, 0],     # 黄色
    [0, 255, 255],     # 青色
    [255, 0, 255],     # 品红色
    [128, 0, 0],       # 深红色
    [0, 128, 0],       # 深绿色
    [0, 0, 128],       # 深蓝色
    [128, 128, 0],     # 橄榄色
    [0, 128, 128],     # 深青色
    [128, 0, 128],     # 紫色
    [255, 128, 0],     # 橙色
    [255, 0, 128],     # 玫瑰色
    [128, 255, 0],     # 黄绿色
    [0, 255, 128],     # 蓝绿色
    [128, 0, 255],     # 紫罗兰色
    [0, 128, 255],     # 天蓝色
    [255, 128, 128],   # 浅红色
    [128, 255, 128],   # 浅绿色
    [128, 128, 255],   # 浅蓝色
    [255, 255, 128],   # 浅黄色
    [128, 255, 255],   # 浅青色
    [255, 128, 255],   # 浅品红色
    [64, 0, 0],        # 暗红色
    [0, 64, 0],        # 暗绿色
    [0, 0, 64],        # 暗蓝色
    [64, 64, 0],       # 暗橄榄色
    [0, 64, 64],       # 暗青色
    [64, 0, 64],       # 暗紫色
    [255, 64, 0],      # 暗橙色
    [255, 0, 64],      # 暗玫瑰色
    [64, 255, 0],      # 暗黄绿色
    [0, 255, 64],      # 暗蓝绿色
    [64, 0, 255],      # 暗紫罗兰色
    [0, 64, 255],      # 暗天蓝色
    [255, 64, 64],     # 暗浅红色
    [64, 255, 64],     # 暗浅绿色
    [64, 64, 255],     # 暗浅蓝色
    [255, 255, 64],    # 暗浅黄色
    [64, 255, 255],    # 暗浅青色
    [255, 64, 255],    # 暗浅品红色
    [192, 192, 192],   # 银色
    [128, 128, 128],   # 灰色
    [64, 64, 64],      # 深灰色
    [255, 255, 255]    # 白色
]

def draw_yolo_results(img, detector,objs, valid_class_id):
    msg_h = image.string_size("1!aA,</?").height()
    for obj in objs:
        if len(valid_class_id) > 0 and obj.class_id not in valid_class_id:
            continue
        img.draw_rect(obj.x, obj.y, obj.w, obj.h, color = image.COLOR_GRAY)
        msg = f'{detector.labels[obj.class_id]}: {obj.score:.2f}'
        img.draw_string(obj.x, obj.y + obj.h - msg_h, msg, color = image.COLOR_GRAY)

def yolo_objs_to_tracker_objs(objs, valid_class_id):
    new = []
    for obj in objs:
        if len(valid_class_id) > 0 and obj.class_id not in valid_class_id:
            continue
        new.append(tracker.Object(obj.x, obj.y, obj.w, obj.h, obj.class_id, obj.score))
    return new

def show_tracks(img : image.Image, tracks, time_count):
    valid = 0
    for track in tracks:
        if track.lost:
            continue
        valid += 1
        color = colors[track.id % len(colors)]
        color = image.Color.from_rgb(color[0], color[1], color[2])
        obj = track.history[-1]
        img.draw_rect(obj.x, obj.y, obj.w, obj.h, color, thickness=2)
        img.draw_string(obj.x, obj.y, f"{track.id} {track.score:.1f}", color, scale=1.3)
        for obj in track.history:
            img.draw_circle(obj.x + obj.w // 2, obj.y + obj.h // 2, 1, color, -1)
    img.draw_string(2, 40, f'valid: {valid}, total: {len(tracks)}, time:{time_count}', image.COLOR_RED, scale=1.0)
def obj_in_roi(obj, roi):
    #calculate the center of the object
    x = obj.x + obj.w // 2
    y = obj.y + obj.h // 2
    if y < roi[1] + roi[3] and y > roi[1]:
        if x <= roi[0]:
            return -1#right of roi
        if x >= roi[0] + roi[2]:
            return 1#left of roi
        return 0#inside the roi
    return None#out of range

def count_tracks(img, count_roi, tracks, count, pass_track_ids):
    #calculate object from left to right
    img.draw_rect(count_roi[0], count_roi[1], count_roi[2], count_roi[3], image.COLOR_YELLOW, thickness=2)
    #we assume: object latest center pos below roi and history pos in roi, it crossed roi from left to right
    for track in tracks:
        if track.lost:
            continue
        obj = track.history[-1]
        ret = obj_in_roi(obj, count_roi)
        if ret is None:
            continue
        #only count when obj pass the roi
        if ret > 0 and track.id not in pass_track_ids:
            #find if last positions in roi
            for o in track.history[::-1][1:]:
                if obj_in_roi(o, count_roi) == 0:
                    count += 1
                    pass_track_ids.append(track.id)
                    break
    msg_h = image.string_size("1!aA,</?", scale=1.3).height()
    img.draw_string(0, img.height() - msg_h, f"left right: {count}", scale=1.3)
    if len(pass_track_ids) > 500: #remove some history we not use########
        pass_track_ids = pass_track_ids[300:]
    return count, pass_track_ids

def is_in_button(x, y, btn_pos):
    return x > btn_pos[0] and x < btn_pos[0] + btn_pos[2] and y > btn_pos[1] and y < btn_pos[1] + btn_pos[3]


def main(disp):
    #configs
    conf_threshold = 0.3       #detect threshold
    iou_threshold = 0.45       #detect iou threshold
    max_lost_buff_time = 120   #the frames for keep lost tracks.
    track_thresh = 0.4         #tracking confidence threshold.
    high_thresh = 0.6          #threshold to add to new track.
    match_thresh = 0.8         #matching threshold for tracking, e.g. one object in two frame iou < match_thresh we think they are the same obj.
    max_history_num = 5        #max tack's position history length.
    show_detect = False        #show detect
    valid_class_id = [0,2,5,7]   #car,bus,truck
    #initiate the servo
    out = pwm.PWM(pwm_id, freq=SERVO_PERIOD, duty=angle_to_duty(0), enable=True)
    #Any object detector, detect more stable the track will more stable
    detector = nn.YOLOv5(model="/root/models/yolov5s.mud", dual_buff = True)

    cam = camera.Camera(detector.input_width(), detector.input_height(), detector.input_format())
    #cam = camera.Camera(640, 480, image.Format.FMT_YVU420SP)
    tracker0 = tracker.ByteTracker(max_lost_buff_time, track_thresh, high_thresh, match_thresh, max_history_num)

    #back button
    img_back = image.load("/maixapp/share/icon/ret.png")
    back_rect = [0, 0, 32, 32]
    ts = touchscreen.TouchScreen()
    back_rect_disp = image.resize_map_pos(cam.width(), cam.height(), disp.width(), disp.height(), image.Fit.FIT_CONTAIN, back_rect[0], back_rect[1], back_rect[2], back_rect[3])

    #counter
    count_roi = [cam.width() - 160, 0, 90, cam.height()]
    left_right_count = 0
    pass_track_ids = []
    time_count = 1

    while not app.need_exit():
        now_time = time.time()
        #one frame per loop
        img = cam.read()
        objs = detector.detect(img, conf_th = conf_threshold, iou_th = iou_threshold)
        if show_detect:
            draw_yolo_results(img, detector, objs, valid_class_id)
        objs = yolo_objs_to_tracker_objs(objs, valid_class_id)
        tracks = tracker0.update(objs)
        show_tracks(img, tracks, time_count)
        left_right_count, pass_track_ids = count_tracks(img, count_roi, tracks, left_right_count, pass_track_ids)
        img.draw_image(0, 0, img_back)
        if left_right_count / time_count >= 1 and time_count >= 80:#more than 90 cars per minute
            left_right_count = 0
            time_count = 0
            for i in range(100):
                out.duty(angle_to_duty(i))
                time.sleep_ms(2)
        elif left_right_count / time_count <=1 and time_count >= 80:#if not congested, switch back
            left_right_count = 0
            time_count = 0
            for i in range(100):
                out.duty(angle_to_duty(100 - i))
                time.sleep_ms(2)
            
        disp.show(img)

        x, y, preesed = ts.read()
        if is_in_button(x, y, back_rect_disp):
            app.set_exit_flag(True)
        time_count += time.time() -now_time#add the time pass during one frame,assuming we ignore the time waste in the process
        time_count = round(time_count,2)


disp = display.Display()
try:
    main(disp)
except Exception:
    import traceback
    msg = traceback.format_exc()
    img = image.Image(disp.width(), disp.height())
    img.draw_string(0, 0, msg, image.COLOR_WHITE)
    disp.show(img)
    while not app.need_exit():
        time.sleep_ms(100)
