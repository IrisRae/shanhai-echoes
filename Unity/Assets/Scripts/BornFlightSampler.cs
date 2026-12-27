using System;

// Each draw samples an independently prepared equal superposition of box modes 1 and 2.
public static class BornFlightSampler
{
    public const double Width = 84, Depth = 144;
    public const double XBeat = 0.11, ZBeat = XBeat * Width * Width / (Depth * Depth);

    public static double Cumulative(double u, double phase)
    {
        double a = Math.PI * u;
        return u - Math.Sin(2 * a) / (4 * Math.PI) - Math.Sin(4 * a) / (8 * Math.PI)
            + Math.Cos(phase) * (Math.Sin(a) - Math.Sin(3 * a) / 3) / Math.PI;
    }

    public static double Quantile(double uniform, double phase)
    {
        double lower = 0, upper = 1;
        for (int i = 0; i < 32; i++)
        {
            double middle = (lower + upper) * 0.5;
            if (Cumulative(middle, phase) < uniform) lower = middle;
            else upper = middle;
        }
        return (lower + upper) * 0.5;
    }
}
