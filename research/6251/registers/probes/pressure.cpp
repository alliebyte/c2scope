// Synthetic register-choice probes: no project code.  Each function aims at one part of the rule.
extern "C" int g(int);
extern "C" int h(int, int);
extern "C" float fg(float);

// more values live across calls than r14..r31 hold: last-register weights, spills and splits
extern "C" int pressure(int *p) {
    int a = p[0], b = p[1], c = p[2], d = p[3], e = p[4], f = p[5], i = p[6], j = p[7], k = p[8], l = p[9];
    int m = p[10], n = p[11], o = p[12], q = p[13], r = p[14], s = p[15], t = p[16], u = p[17], v = p[18], w = p[19];
    int z = g(a);
    z += g(b) * c + d; z ^= g(e) + f; z += g(i) - j; z ^= g(k) * l; z += g(m) + n; z ^= g(o) - q;
    z += g(r) * s; z ^= g(t) + u; z += g(v) - w;
    return z + a * b + c * d + e * f + i * j + k * l + m * n + o * q + r * s + t * u + v * w;
}

// many volatile values at once, no call
extern "C" int volatiles(const int *p, int n) {
    int a = 0, b = 1, c = 2, d = 3, e = 4, f = 5, s = 6, t = 7, u = 8;
    for (int i = 0; i < n; i++) {
        a += p[i] ^ b; b += a * c; c ^= b + d; d += c - e; e ^= d * f; f += e ^ s; s += f - t; t ^= s + u; u += t * a;
    }
    return a ^ b ^ c ^ d ^ e ^ f ^ s ^ t ^ u;
}

// copies: arguments moved between positions, partners that prefer one another's register
extern "C" int copies(int a, int b, int c) {
    int x = b, y = c, z = a;
    for (int i = 0; i < 4; i++) { int t = x; x = y; y = z; z = h(t, x); }
    return h(z, h(x, y));
}

// neighbours that want the same register: the neighbour preference term decides
extern "C" int wants(int a, int b) {
    int x = a * 3 + b, y = a - b * 5, r = h(y, x);
    return h(r, y) + h(x, r);
}

// both classes
extern "C" float floats(const float *p, int n) {
    float a = p[0], b = p[1], c = p[2], s = 0.0f;
    for (int i = 0; i < n; i++) { s += a * p[i] + b; a = b * s - c; b = c + a; c = s * b; }
    return fg(s) + a * b - c;
}
extern "C" float floatcall(float a, float b, float c) {
    float x = fg(a), y = fg(b), z = fg(c);
    return x * y + z * a - b * c;
}

// several blocks and a switch
extern "C" int blocks(int *p, int n, int k) {
    int r = 0, i;
    for (i = 0; i < n; i++) {
        int v = p[i];
        switch (v & 7) {
        case 0: r += v; break;
        case 1: r ^= k; p[i] = r; break;
        case 2: r = g(r); break;
        case 3: k += r; break;
        case 4: p[i] = k * v; break;
        default: r -= p[n - i - 1];
        }
    }
    return r + k;
}
