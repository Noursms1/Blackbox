// A constructor initializer is a call, and a static constructor is its own
// definition: it is not the instance constructor and must not share its node.
namespace Legacy.Ctor
{
    public class Base
    {
        public Base(int x) {}
    }

    public class Child : Base
    {
        public Child() : base(1) {}
    }

    public class Boot
    {
        static Boot()
        {
            Init();
        }

        public Boot()
        {
            Init();
        }

        public static void Init() {}
    }
}
