#include <Servo.h>
Servo myservo;

void setup() {
  Serial.begin(115200);
  myservo.attach(9); 
  //初始化为原始位置
  myservo.write(0);
}
void loop() {
  if (Serial.available() > 0) {
    char cmd = Serial.read();
    if (cmd == 'F') {
      //前进一个单位（转到90°）
      myservo.write(90);
      Serial.println("前进命令已执行");
    }
    else if (cmd == 'B') {
      //后退一个单位（返回原位）
      myservo.write(0);
      Serial.println("后退命令已执行");
    }
  }
}
