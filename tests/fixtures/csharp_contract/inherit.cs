// The base type is in this tree, so its members are in reach of the derived
// type: `this.Step()`, `Step()` and `base.Step()` all name the same method.
namespace Legacy.Inherit
{
    public class Base
    {
        public void Step() {}
    }

    public class Child : Base
    {
        public void Run()
        {
            this.Step();
            Step();
            base.Step();
        }
    }
}
