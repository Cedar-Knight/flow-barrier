import time, sensor, image
from maix import display
import lcd
import KPU
import machine
#初始化摄像头
sensor.reset()
sensor.set_pixformat(sensor.RGB565)
sensor.set_framesize(sensor.QVGA)
sensor.run(1)
#加载车辆检测模型
task = KPU.load("")#模型得路径
uart = machine.UART(, , timeout=, read_buf_len=)#一些参数(待调)
def count_vehicles():
    img = sensor.snapshot()
    #调用模型进行检测
    objects = KPU.run_yolo2(task, img)
    vehicles = []
    if objects:
        for obj in objects:
            #根据类别（例如车辆类别编号）判断是否为车辆
            if obj.classid == 1:
                vehicles.append(obj)
    for obj in vehicles:
        img.draw_rectangle(obj.rect(), color=(255, 0, 0))
    display.show(img)
    return len(vehicles)
#时间控制变量（以毫秒计）
last_minute_time = time.ticks_ms()
start_interval_time = time.ticks_ms()
#连续未达标的累计分钟数
fail_interval = 0
while True:
    current_time = time.ticks_ms()
    #每一分钟进行一次计数判断
    if time.ticks_diff(current_time, last_minute_time) >= 60000:
        vehicle_count = count_vehicles()
        print("本分钟检测车辆数:", vehicle_count)
        if vehicle_count >= 50:
            uart.write("F")
            print("车辆数达标，发送前进指令")
            #重置未达标累计时间
            fail_interval = 0
            start_interval_time = current_time
        else:
            #未达到阈值，累计未达标时间每分钟计一次
            fail_interval += 1
            print("未达标累计分钟数:", fail_interval)
            #如果累计未达标时间达到10分钟发送后退指令给Arduino
            if fail_interval >= 10:
                uart.write("B")
                print("连续10分钟未达标，发送后退指令")
                #重置累计时间
                fail_interval = 0
                start_interval_time = current_time
        last_minute_time = current_time
    time.sleep(100)
