// Synthetic register-choice probe: no project code.
extern "C" int g(int); extern "C" int h(int,int); extern "C" void sink(int*);
extern "C" int leaf(int a,int b,int c){ int x=a*b; int y=b+c; int i; for(i=0;i<c;i++){ x+=y*i; y^=x; } return x-y; }
extern "C" int crossing(int a,int b,int c){ int x=g(a); int y=g(b); int z=h(x,c); return x+y*z+a+b; }
