// ZONA 30 — Arduino UNO Q. The Linux side sends level 0..13 or 14 (radio unavailable).
#include "PanelRouter.h"
#include <Arduino_LED_Matrix.h>
#include <Arduino_Modulino.h>

Arduino_LED_Matrix panel;
ModulinoButtons keys;
ModulinoJoystick stick;
ModulinoMovement motion;
uint8_t frame[104];
PanelRouter *router=nullptr;
uint32_t lastBeat=0, keySince=0, greetingSince=0;
int incoming=14, hardware=0;
bool buttonsOK, stickOK, motionOK, greeting=false;
int previous=0, saved=0, leds=-1;

// A new host session invalidates every old shutdown request. A held key
// cannot arm another request until A and C have both been released.
enum Shutdown { Idle, Pending, Confirmed, Rejected };
Shutdown shutdownState=Idle;
bool armed=false, session=false;
uint32_t requestedAt=0;
constexpr int HELLO=16, ACCEPT_HALT=15, HELLO_REPLY=32, HALT_REPLY=16;
constexpr uint32_t LINK_MS=3500, REQUEST_MS=3000;
bool online(uint32_t now) { return session && now-lastBeat<LINK_MS; }
const uint8_t digits[10][5] = {
  {7,5,5,5,7},{2,6,2,2,7},{7,1,7,4,7},{7,1,7,1,7},{5,5,7,1,1},
  {7,4,7,1,7},{7,4,7,5,7},{7,1,2,2,2},{7,5,7,5,7},{7,5,7,1,7}
};

// All callbacks run synchronously in loop(). Bit 3 is a request, never
// an acknowledgement. Linux sends ACCEPT_HALT only after sync completed.
int zonaMeter(int level) {
  const uint32_t now=millis();
  if (level==HELLO) {
    session=true;
    shutdownState=Idle;
    armed=false;
    incoming=14;
    lastBeat=now;
    return HELLO_REPLY | hardware;
  }
  if (!online(now)) return -1;
  if (level==ACCEPT_HALT) {
    if (shutdownState!=Pending || now-requestedAt>=REQUEST_MS) return -1;
    shutdownState=Confirmed;
    lastBeat=now;
    return HALT_REPLY | hardware;
  }
  if (level<0 || level>14) return -1;
  if (shutdownState==Pending && now-requestedAt>=REQUEST_MS) shutdownState=Rejected;
  incoming=level;
  lastBeat=now;
  return hardware | (shutdownState==Pending ? 8 : 0);
}
void pixel(int x, int y, int v=255) {
  if (x>=0 && x<13 && y>=0 && y<8) frame[y*13+x]=v;
}
void number(int n) {
  for(int d=0;d<2;d++) for(int r=0;r<5;r++) for(int c=0;c<3;c++)
    if(digits[d ? n%10 : n/10][r] & (4>>c)) pixel(3+d*4+c,1+r);
}
void heart() {
  const uint16_t glyph[]={0x066,0x0ff,0x0ff,0x07e,0x03c,0x018};
  for(int y=0;y<6;y++) for(int x=0;x<8;x++) if(glyph[y] & (1<<x)) pixel(2+x,y+1);
}
void columns(int n,int top,int bottom) {
  for(int x=0;x<n;x++) for(int y=top;y<=bottom;y++) pixel(x,y);
}
void setLamps(int value) {
  if (buttonsOK && leds!=value) {keys.setLeds(value&1,value&2,value&4); leds=value;}
}
void setup() {
  panel.begin();
  panel.setGrayscaleBits(8);
  pixel(6,3);panel.draw(frame);
  Modulino.begin();
  buttonsOK=keys.begin();
  stickOK=stick.begin();
  Wire1.beginTransmission(0x6a);
  motionOK=(Wire1.endTransmission()==0) && motion.begin();
  hardware=(buttonsOK?1:0)|(stickOK?2:0)|(motionOK?4:0);
  setLamps(0);
  ARDUINO_ROUTER_SERIAL.begin(115200);
  static PanelRouter channel(ARDUINO_ROUTER_SERIAL);
  router=&channel;
  router->begin(zonaMeter);
}
void loop() {
  router->poll(millis(),lastBeat);
  const uint32_t t=millis();
  int level=online(t) ? incoming : 14;
  if (shutdownState==Pending && (!online(t) || t-requestedAt>=REQUEST_MS))
    shutdownState=Rejected;
  int pressed=0;
  if(buttonsOK) {
    uint8_t b[3]={};
    if(keys.read(b,3)) pressed=(b[0]==1?1:0)|(b[1]==1?2:0)|(b[2]==1?4:0);
  }
  if(stickOK) {
    stick.update();
    if(stick.isPressed()) pressed|=8;
  }
  // The live scale is the default. A short tap must not replace it.
  const bool chord=(pressed&5)==5;
  if (pressed!=previous) {
    keySince=t;
    if (pressed==2) saved=level<=13 ? level : 0;
    if (pressed==4 && !(previous&4)) {
      greeting=true;
      greetingSince=t;
    }
    if (chord) greeting=false;
    previous=pressed;
  }
  const uint32_t held=t-keySince;
  const uint32_t age=t-greetingSince;
  if (age>=6500) greeting=false;
  if ((pressed&5)==0) {
    if (shutdownState==Rejected) shutdownState=Idle;
    if (shutdownState==Idle && online(t)) armed=true;
  }
  if (chord && held>=4000 && armed && shutdownState==Idle) {
    armed=false;
    requestedAt=t;
    shutdownState=online(t) ? Pending : Rejected;
  }
  const int inspect=held>=400 ? pressed : 0;
  memset(frame,0,sizeof(frame));
  int lamps = (level>0 && level<=13) ? (level>=10 ? 7 : level>=6 ? 3 : 1) : 0;
  if(shutdownState==Rejected || (chord && shutdownState!=Confirmed &&
      (!online(t) || (!armed && shutdownState==Idle)))) {
    lamps=0;
    for(int k=0;k<7;k++){pixel(3+k,k);pixel(9-k,k);}
  } else if(shutdownState!=Idle || chord) {
    lamps=0;
    if(shutdownState==Confirmed) {
      for(int x=3;x<=9;x++){pixel(x,1);pixel(x,6);}
      for(int y=2;y<6;y++){pixel(3,y);pixel(9,y);}
    } else columns(shutdownState==Pending ? 13 : 1+held/320,3,4);
  } else if(greeting) {
    if((age/1100)%2==0) number(30);else heart();
    lamps=(age/250)%2?7:0;
  } else if(level==14) {
    for(int k=0;k<7;k++){pixel(3+k,k);pixel(9-k,k);}
    lamps=0;
  } else if(inspect==1 && motionOK) {
    // Show tilt only while A is held.
    int x=6,y=3;
    if(motion.update()) {
      x=constrain(6+(int)(motion.getX()*7),1,11);
      y=constrain(3+(int)(motion.getY()*5),1,6);
    }
    pixel(x,y);pixel(x-1,y,90);pixel(x+1,y,90);pixel(x,y+1,90);pixel(x,y-1,90);
    lamps=1;
  } else if(inspect==2) {
    columns(saved,0,2);columns(level,5,7);lamps=2;
    if(!level) pixel((t/140)%13,6);
  } else if(inspect==8) {
    number(level);
  } else if(level==0) {
    int pos=(t/120)%24;
    pixel(pos<=12?pos:24-pos,3);
  } else {
    columns(level,0,7);
  }
  panel.draw(frame);
  setLamps(lamps);
  delay(35);
}
