using System;

namespace App;

public class Repo {
  public int Load(int k) {
    if (k > 0) {
      return Save(k);
    }
    return 0;
  }

  private int Save(int k) { return k; }
}
