// A call inside a property accessor or a field initializer has a caller, and
// that caller is not the type.
namespace Legacy.Accessors
{
    public class Holder
    {
        private int _v = Seed();

        public int Value
        {
            get { return Compute(); }
            set { _v = Normalise(value); }
        }

        public int Expr => Compute();

        private static int Seed() { return 1; }
        private int Compute() { return 1; }
        private int Normalise(int x) { return x; }
    }
}
