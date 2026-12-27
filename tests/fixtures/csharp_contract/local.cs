// A local function is a definition in this tree: a call to it resolves, and a
// call inside it belongs to the local function, not to the method around it.
namespace Legacy.Local
{
    public class Outer
    {
        public void Run()
        {
            int Twice(int y) => Helper(y) * 2;
            Twice(1);
            Make<int>();
        }

        private int Helper(int y) => y;

        private void Make<T>() {}
    }
}
