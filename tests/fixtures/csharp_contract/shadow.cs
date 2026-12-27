// A field inherited from a base type hides the type of the same name.
// C# looks a simple name up in the enclosing type and its base types before
// it looks in the namespace, so `Repo.Open()` here is the field, not the type.
using System;

namespace Legacy.Shadow
{
    public class Repo
    {
        public void Open() {}
    }

    public class Store
    {
        public void Open() {}
    }

    public interface IStore
    {
        void Close();
    }

    public class Base
    {
        protected Store Repo = null;
    }

    public class Service : Base
    {
        public void Run(IStore store)
        {
            Repo.Open();
            store.Close();
            Console.WriteLine("done");
        }
    }
}
