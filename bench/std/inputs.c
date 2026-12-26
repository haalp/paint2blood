// Inputs for each function of math.blood: usual ones, ones near its limits, small ones and any bits at all.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
static uint64_t s; static uint64_t r(){uint64_t z=(s+=0x9e3779b97f4a7c15ull);z=(z^(z>>30))*0xbf58476d1ce4e5b9ull;z=(z^(z>>27))*0x94d049bb133111ebull;return z^(z>>31);}
static double u(){return (r()>>11)*0x1p-53;}
static uint64_t b(double d){uint64_t v;memcpy(&v,&d,8);return v;}
static double any(){double d;uint64_t v;do{v=r();memcpy(&d,&v,8);}while(!isfinite(d));return d;}
static double sp(double lo,double hi){return lo+(hi-lo)*u();}
static double lg(double e0,double e1){return (r()&1?1:-1)*exp2(sp(e0,e1));}
int main(int c,char**v){s=strtoull(v[1],0,10);long n=atol(v[2]);
double lo[]={-746,-1076,-38,-20,-711,-711,0,-1,0,0,-10,-10,-10,-1,-1,-10,-10,-6.1,-6,0,0,0},hi[]={710,1024,710,20,711,711,10,10,10,10,10,10,10,1,1,10,10,6.1,28,0,0,0};
for(int f=0;f<22;f++)for(long i=0;i<n;i++){double x,y=0;int k=i%4;
 if(f<19){ x=k==0?sp(lo[f],hi[f]):k==1?sp(lo[f],hi[f])/64:k==2?lg(-30,f==15||f==16||f==11?40:4):any(); if(f==6||f==8||f==9){x=fabs(x); if(k==1)x=sp(.5,2);} if(f==7&&x<-1)x=-x; if((f==13||f==14)&&fabs(x)>1)x=1/x; }
 else if(f==19){ x=k==3?fabs(any()):k==0?sp(0,100):k==1?sp(.5,2):exp2(sp(-60,60)); double m=700/fabs(log(x)+1e-9); if(m>1e6)m=1e6; y=k==1&&(i&4)?(double)(long)sp(-20,20):sp(-m,m); }
 else {x=k==3?any():lg(-20,20);y=k==3?any():k==1?x*sp(.5,2):lg(-20,20);}
 printf("%d %llu %llu\n",f,(unsigned long long)b(x),(unsigned long long)b(y));}}
