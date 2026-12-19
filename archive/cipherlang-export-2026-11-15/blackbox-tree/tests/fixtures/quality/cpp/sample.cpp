#include "util.h"
#include <vector>

namespace demo {

class Engine {
 public:
  int go(int k) {
    if (k > 0) {
      return step(k);
    }
    return 0;
  }

 private:
  int step(int k) { return k + 1; }
};

}  // namespace demo

int main() {
  demo::Engine e;
  return e.go(1);
}
