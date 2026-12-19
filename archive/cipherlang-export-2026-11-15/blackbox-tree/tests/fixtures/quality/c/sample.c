#include "util.h"
#include <stdio.h>

static int helper(int x) {
  if (x > 0) {
    return x * 2;
  }
  return 0;
}

int main(void) {
  int r = helper(3);
  printf("%d\n", r);
  return 0;
}
