// Every class has a constructor. A class that declares none has the implicit
// parameterless one, and `new Plain()` names it.
namespace Legacy.Creation
{
    public class Plain { }

    public class User
    {
        public void Run()
        {
            var p = new Plain();
        }
    }
}
