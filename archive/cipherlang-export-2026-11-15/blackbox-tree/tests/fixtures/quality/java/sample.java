package demo;

import java.util.List;

public class Worker extends Base {
  public int run(int n) {
    if (n > 0) {
      return calc(n);
    }
    return 0;
  }

  private int calc(int x) {
    return x * 2;
  }
}
