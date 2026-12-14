using System;

namespace TidalBarrier {
    // Kinematic trajectory of a pinned chain. Two identical wheeled end carriages
    // follow the solved endpoint tracks. This does not solve structural dynamics.
    internal sealed class Articulation {
        internal const int Count=68, Steps=416;
        internal const double Link=2.0,Shift=5.0,Tire=.323;
        internal readonly double[,] X=new double[Steps+1,Count+1];
        internal readonly double[,] Z=new double[Steps+1,Count+1];
        internal readonly double[] Roll=new double[Steps+1],Steer=new double[Steps+1],
            JointAngle=new double[Steps+1],LengthError=new double[Steps+1],PeakTravel=new double[Steps+1];
        internal static readonly Articulation Table=new Articulation();
        private static double Ease(double t){
            if(t<=0)return 0;if(t>=1)return 1;
            return t*t*t*(10.0+t*(-15.0+6.0*t));
        }
        private static double Hypot(double x,double z){return Math.Sqrt(x*x+z*z);}
        private Articulation(){
            const int half=Count/2;
            for(int f=0;f<=Steps;f++){
                double t=(double)f/Steps;
                for(int j=0;j<=Count;j++){
                    double u=(double)Math.Min(j,Count-j)/half;
                    double delay=.585*(u+u*u-u*u*u);
                    // Endpoint motion leads. Zero slope at the central joint avoids a kink.
                    Z[f,j]=Shift*(.92*Ease((t-delay)/.415)+.08*Ease(t));
                }
                X[f,half]=0;
                for(int j=half;j<Count;j++){
                    double dz=Z[f,j+1]-Z[f,j];
                    if(Math.Abs(dz)>=Link)throw new Exception("Impossible hinge displacement");
                    double dx=Math.Sqrt(Link*Link-dz*dz);
                    X[f,j+1]=X[f,j]+dx;
                    X[f,Count-j-1]=-X[f,j+1];
                }
                double prior=0;
                for(int j=0;j<=Count;j++){
                    if(f>0)PeakTravel[f]=Math.Max(PeakTravel[f],Hypot(X[f,j]-X[f-1,j],Z[f,j]-Z[f-1,j]));
                    if(j==Count)break;
                    double dx=X[f,j+1]-X[f,j],dz=Z[f,j+1]-Z[f,j];
                    double yaw=Math.Atan2(dz,dx)*180/Math.PI;
                    if(j!=0)JointAngle[f]=Math.Max(JointAngle[f],Math.Abs(yaw-prior));
                    prior=yaw;
                    LengthError[f]=Math.Max(LengthError[f],Math.Abs(Hypot(dx,dz)-Link));
                }
                if(f>0)Roll[f]=Roll[f-1]+Hypot(X[f,Count]-X[f-1,Count],Z[f,Count]-Z[f-1,Count])/Tire;
                Confirm(f);
            }
            for(int f=1;f<Steps;f++)
                Steer[f]=Math.Atan2(X[f+1,Count]-X[f-1,Count],Z[f+1,Count]-Z[f-1,Count]);
            Steer[Steps]=0;
        }
        internal void Confirm(int frame){
            if(frame<0||frame>Steps||!(JointAngle[frame]<10.0&&LengthError[frame]<.000001&&PeakTravel[frame]<.09))
                throw new InvalidOperationException("Motion envelope");
            for(int i=0;i<=Count;i++){
                double x=X[frame,i],z=Z[frame,i];
                if(!(x>=-68.000001&&x<=68.000001&&z>=-.000001&&z<=Shift+.000001)||
                   (i>0&&x<=X[frame,i-1])||(frame>0&&z<Z[frame-1,i]-.000001)||
                   (frame==Steps&&Math.Abs(z-Shift)>.000001))
                    throw new InvalidOperationException("Pin alignment");
                if(i>0&&Math.Abs(Hypot(x-X[frame,i-1],z-Z[frame,i-1])-Link)>.000001)
                    throw new InvalidOperationException("Broken link");
            }
        }
    }
}
