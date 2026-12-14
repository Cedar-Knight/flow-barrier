namespace TidalSight {
    // The arrival generator is separate from all optical processing.
    internal static class ArrivalSeed {
#if SHOW_TEST
        internal static readonly int Value=Read();
        private static int Read(){
            string path=Host.FileAt("seed.txt");
            if(!System.IO.File.Exists(path))return 3917;
            int value;
            if(!int.TryParse(System.IO.File.ReadAllText(path).Trim(),out value)||value<1||value>1000000)
                throw new System.ArgumentException("Arrival seed");
            return value;
        }
#else
        internal const int Value=3917;
#endif
    }
}
