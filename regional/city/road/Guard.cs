// Independent veto path. No traffic estimates, camera pixels, time-of-day or
// vehicle budget can substitute for an empty protected lane and resolved paths.
using System;
using System.IO;
using ColossalFramework;
using UnityEngine;

namespace TidalCity {
    internal sealed partial class Export {
        private Street street;
        private StreamWriter guard,positions,events,queries;
        private StreamWriter pathAudit,protection;
        private int diagRows;
        private int state,entered,clearHits,withdrawals;
        private bool first,returning,finished,retry;
        private int missingUntil=-1;
        private bool gapGate;
        private int gapHits;
        private long scans;
        private struct Reading {
            public int allocation,pending,invalid,matches,live,parked,onPath,disputed;
            public uint example;
            public bool Empty { get{return pending==0&&invalid==0&&matches==0&&live==0&&parked==0&&onPath==0;} }
        }
        private bool InLane(PathUnit.Position p){
            foreach(var e in street.links)if(p.m_segment==e.id&&p.m_lane==e.slot)return true;
            return false;
        }
        private void Reservations(ref Reading r){
            interesting.Clear();
#if CITY_END_GUARD
            bool screen=ScreenTerminals();
            int arrivals=0;
#endif
            var manager=Singleton<PathManager>.instance;
            manager.WaitForAllPaths();
            var paths=manager.m_pathUnits.m_buffer;
            for(uint id=1;id<paths.Length;id++){
                if((paths[id].m_simulationFlags&PathUnit.SimulationFlags.FLAG_CREATED)==0)continue;
                r.allocation++;
                var flags=paths[id].m_pathFindFlags;
                if((flags&PathUnit.FLAG_FAILED)!=0)continue;
                if((flags&(PathUnit.FLAG_CALCULATING|PathUnit.FLAG_QUEUED))!=0){r.pending++;continue;}
                int count=paths[id].m_positionCount;
                if((flags&PathUnit.FLAG_READY)==0||count==0||count>PathUnit.MAX_POSITIONS){
                    if(diagRows++<50)pathAudit.WriteLine(tick+","+id+","+(int)flags+","+count+","+paths[id].m_referenceCount+","+paths[id].m_nextPathUnit+",0,0");
                    r.invalid++;continue;
                }
#if CITY_END_GUARD
                if(screen&&paths[id].m_nextPathUnit==0){
                    var last=paths[id].GetPosition(count-1);
                    if(IsTerminal(last)){
                        arrivals++;
                        terminalLog.WriteLine(tick+","+id+","+(count-1)+","+count+",0,"+last.m_segment+","+last.m_lane+","+last.m_offset);
                    }
                }
#endif
                // Includes the entire retained unit, even if some positions are behind
                // a car. This deliberately delays release rather than guessing progress.
                for(int k=0;k<count;k++){
                    PathUnit.Position p;
                    bool ok=paths[id].GetPosition(k,out p);
                    // A false usability flag can accompany a concrete slot, e.g.
                    // in a route loaded from the scenario. Read both accessors.
                    // Include stale target references, and veto ambiguous reads.
                    if(!ok||p.m_segment==0){
                        var raw=paths[id].GetPosition(k);
                        Unknown(id,k,ok,p);r.disputed++;
                        if(raw.m_segment==0||raw.m_segment!=p.m_segment||raw.m_lane!=p.m_lane||raw.m_offset!=p.m_offset)
                            r.invalid++;
                        if(!InLane(p))p=raw;
                    }
                    if(!InLane(p))continue;
                    if(tick%256==0||state==1||state==2)
                        pathAudit.WriteLine(tick+","+id+","+(int)flags+","+count+","+paths[id].m_referenceCount+","+paths[id].m_nextPathUnit+","+p.m_segment+","+p.m_lane);
                    interesting[id]=k;
                    r.matches++;r.example=id;break;
                }
            }
#if CITY_END_GUARD
            RememberTerminals(screen,arrivals,ref r);
#endif
            if(tick%256==0||tick==32||tick==street.requestAt)TraceOwners();
        }
        private static bool Clip(float a,float b,float limit,ref float t0,ref float t1){
            float delta=b-a;
            if(Math.Abs(delta)<.00001f)return Math.Abs(a)<=limit;
            float x=(-limit-a)/delta,y=(limit-a)/delta;
            t0=Math.Max(t0,Math.Min(x,y));t1=Math.Min(t1,Math.Max(x,y));
            return t0<=t1;
        }
        private static bool Crosses(Vector3[] line,Vector3 point,Quaternion rotation,Vector3 size){
            // Segment vs expanded oriented vehicle rectangle in local coordinates.
            // A conservative 1.55 m corridor on either side of the surveyed centre.
            var inverse=Quaternion.Inverse(rotation);
            var a=inverse*(line[0]-point);
            for(int i=1;i<line.Length;i++){
                var b=inverse*(line[i]-point);
                float lo=0,hi=1;
                if(Clip(a.x,b.x,size.x*.5f+1.55f,ref lo,ref hi)&&
                   Clip(a.z,b.z,size.z*.5f+1.55f,ref lo,ref hi)&&
                   Clip(a.y,b.y,size.y+1.5f,ref lo,ref hi))return true;
                a=b;
            }
            return false;
        }
        private void Evidence(Street.Link link,int v,Vehicle data,uint unit,Vector3 point,Vector3 velocity,bool hit,bool assigned){
            float along=0,d2=float.MaxValue,speed=0;
            for(int j=1;j<link.witness.Length;j++){
                var a=link.witness[j-1];
                var u=link.witness[j]-a;
                float k=Mathf.Clamp01(Vector3.Dot(point-a,u)/Mathf.Max(.001f,u.sqrMagnitude));
                float z=(point-a-k*u).sqrMagnitude;
                if(z>=d2)continue;
                d2=z;along=(j-1+k)/(link.witness.Length-1);
                speed=Vector3.Dot(velocity,u.normalized);
            }
            if(!link.towardsEnd){along=1-along;speed=-speed;}
            positions.WriteLine(tick+","+state+","+link.id+","+link.slot+","+link.lane+","+v+","+data.m_infoIndex+","+unit+","+
                F(along)+","+F(Mathf.Sqrt(d2))+","+F(speed)+","+(hit?1:0)+","+(assigned?1:0)+","+V(point));
        }
        private void Physical(ref Reading r,bool detail,bool inspectParked){
            bodies.Clear();affected.Clear();
            var vm=Singleton<VehicleManager>.instance;
            var cars=vm.m_vehicles.m_buffer;
            var paths=Singleton<PathManager>.instance.m_pathUnits.m_buffer;
            for(int i=1;i<cars.Length;i++){
                if((cars[i].m_flags&Vehicle.Flags.Spawned)==0)continue;
                var point=cars[i].GetLastFramePosition();
                bool seen=false,near=false,tracked=false;
#if CITY_RAIL
                if(InRegion(point)){
                    var profile=cars[i].Info;
                    if(profile==null)r.invalid++;
                    else if(RailOverlap(i,point,cars[i].GetLastFrameData().m_rotation,profile.m_generatedInfo.m_size,ref r)){
                        r.live++;seen=true;
                    }
                }
#endif
                foreach(var e in street.links){
                    if((point-e.mid).sqrMagnitude>135*135)continue;
                    var info=cars[i].Info;
                    if(info==null){r.invalid++;break;}
                    var v=cars[i];
                    var frame=v.GetLastFrameData();
                    uint path=v.m_path;
                    PathUnit.Position p=new PathUnit.Position();
                    if(path>0&&v.m_pathPositionIndex!=255&&(v.m_pathPositionIndex>>1)<PathUnit.MAX_POSITIONS)
                        p=paths[path].GetPosition(v.m_pathPositionIndex>>1);
                    bool assigned=p.m_segment==e.id&&p.m_lane==e.slot;
                    var size=info.m_generatedInfo.m_size;
                    if(!(size.x>0&&size.z>0)){r.invalid++;break;}
                    bool hit=Crosses(e.witness,point,frame.m_rotation,size);
                    near=true;
                    // Include approaches, vehicles joining across a live lane at
                    // the curb, and drivers still draining a closed slot.
                    if(assigned)tracked=true;
                    if(hit&&!seen){r.live++;seen=true;}
                    if(assigned)r.onPath++;
                    if(detail&&(hit||assigned))Evidence(e,i,v,path,point,frame.m_velocity,hit,assigned);
                }
                if(near)Footprint(i,cars[i],point,cars[i].GetLastFrameData().m_rotation,
                                          cars[i].Info.m_generatedInfo.m_size,tracked);
            }
            ExportNeighbours();
            if(!inspectParked)return;
            var stopped=vm.m_parkedVehicles.m_buffer;
            for(int i=1;i<stopped.Length;i++){
                if(((VehicleParked.Flags)stopped[i].m_flags&(VehicleParked.Flags.Created|VehicleParked.Flags.Deleted))!=VehicleParked.Flags.Created)continue;
                Vector3 p=stopped[i].m_position;
#if CITY_CURB_FREEZE
                if(Parking.Inside(p))currentParked.Add(i);
#endif
#if CITY_RAIL
                if(InRegion(p)){
                    var profile=stopped[i].Info;
                    if(profile==null)r.invalid++;
                    else if(RailOverlap(-i,p,stopped[i].m_rotation,profile.m_generatedInfo.m_size,ref r)){
                        r.parked++;continue;
                    }
                }
#endif
                foreach(var e in street.links){
                    if((p-e.mid).sqrMagnitude>135*135)continue;
                    var info=stopped[i].Info;
                    if(info==null){r.invalid++;break;}
                    if(Crosses(e.witness,p,stopped[i].m_rotation,info.m_generatedInfo.m_size)){r.parked++;break;}
                }
            }
        }
        private void Note(string name,int now,Reading r){
#if CITY_FILM
            Host.Caption(tick,name,now,returning);
#endif
            events.WriteLine(tick+","+name+","+state+","+now+","+r.live+","+r.parked+","+r.onPath+","+r.matches+","+
                r.invalid+","+r.pending+","+clearHits);
            events.Flush();
            Host.Log("ROAD "+tick+" "+name+" "+state+"->"+now+" live="+r.live+" reserved="+r.matches+" invalid="+r.invalid+" pending="+r.pending);
        }
        private void Set(int now,string action,Reading r){
            AboutToChange();
            if(state!=Street.Base&&state!=Street.Borrowed&&
               (!first||!r.Empty||clearHits<2||tick<missingUntil))throw new Exception("Transition without clearance");
#if CITY_RAIL
            if(!RailLatched(action))throw new Exception("Unlatched rail");
#endif
#if CITY_TURN
            if(now==Street.Borrowed)sideTurn.Install(tick);
#endif
#if CITY_CHANNEL
            if(state==Street.Borrowed&&now==Street.Reserved)inside.Remove(tick,"OFF");
#endif
            street.Apply(state,now);
#if CITY_WEST
            if(now==Street.Borrowed)inlet.Install(tick);
#endif
#if CITY_CHANNEL
            if(now==Street.Borrowed)inside.Install(tick);
#endif
#if CITY_CURB_FREEZE
            if(action=="WITHDRAW")Parking.Toggle(true);
            if(action=="RESTORED")Parking.Toggle(false);
#endif
#if CITY_TURN
            if(state==Street.Borrowed&&now==Street.Reserved)sideTurn.Withdraw(tick);
#endif
#if CITY_ARRIVAL
            Arrival.Inspect(street,now,tick);
#endif
            Note(action,now,r);
            state=now;entered=tick;clearHits=0;
            gapHits=0;
        }
        // Removing a live lane type can make the native AI invalidate its
        // occupants' paths. Postpone that operation. Upstream bookings may
        // drain after the first withdrawal but must be gone BEFORE the return.
        private bool CanWithdraw(bool back,Reading r){
            if(!gapGate)return true;
            int requested=back?entered+street.holdFor:street.requestAt;
            if(tick==requested)Note(back?"ASK_RETURN":"ASK",state,r);
#if CITY_WEST
            if(back&&tick==requested)inlet.Release(tick,"OFF");
#endif
#if CITY_CURB
            if(back)CheckDrain(r,tick==requested);
#endif
            bool ok=r.live==0&&r.parked==0&&r.onPath==0&&r.invalid==0&&r.pending==0&&
                    (!back||r.matches==0);
            gapHits=ok?gapHits+1:0;
            return gapHits>=2;
        }
#if CITY_TURN
        private SideTurn sideTurn;
#endif
#if CITY_WEST
        private Inlet inlet;
#endif
#if CITY_CHANNEL
        private Inside inside;
#endif
        private void OpenStreetFiles(){
            street=Host.Current;
            if(street==null)return;
            gapGate=File.Exists(Host.FileAt("gap.txt"));
            guard=Open("checks");
            if(street.laneRefresh){
                streetStock=Open("street-stock");
                streetStock.WriteLine("tick,offset,state,id,model,owner,x,y,z,count");
            }
#if CITY_WEST
            inlet=new Inlet(street);
#endif
#if CITY_RAIL
            BeginRail();
#if CITY_END_GUARD
            OpenTerminals();
#endif
#endif
#if CITY_TURN
            sideTurn=new SideTurn(street);
#endif
#if CITY_CHANNEL
            inside=new Inside(street);
#endif
#if CITY_CURB_FREEZE
            BeginCurb();
#endif
            OpenRepairs();
            footprints=Open("footprints");
            footprints.WriteLine("tick,state,vehicle,root,target,affected,x,y,z,fx,fz,width,height,length");
            protection=Open("protection");
            protection.WriteLine("tick,state,returning,armed,signal,physical,parked,current,scan,unknown,pending,reservations");
            ownership=Open("owners");
            ownership.WriteLine("tick,unit,slot,type,id,head,depth,index,flags,target,distance");
            decode=Open("decode");
            decode.WriteLine("tick,unit,flags,positions,refs,next,vehicles,lanes,index,success,segment,raw,slot,offset");
            pathAudit=Open("reservations");
            pathAudit.WriteLine("tick,id,flags,positions,references,next,segment,slot");
            guard.WriteLine("tick,state,returning,physical,parked,current,units,reservations,pending,unknown,example,available,consecutive,disputed_positions");
            positions=Open("witness");
            positions.WriteLine("tick,state,segment,slot,lane_id,vehicle,model,path,progress,distance,along,intersect,assigned,x,y,z");
            events=Open("actions");
            events.WriteLine("tick,action,old,new,physical,parked,current,reservations,unknown,pending,consecutive");
            queries=Open("routes");
            queries.WriteLine("tick,state,from,to,ready,unit,segment,slot,lane,offset");
            using(var meta=Open("strip")){
                meta.WriteLine("section,segment,slot,lane_id,template,positive,length,ax,ay,az,bx,by,bz");
                int section=0;
                foreach(var e in street.links){
                    var lane=Singleton<NetManager>.instance.m_lanes.m_buffer[e.lane];
                    meta.WriteLine((section++)+","+e.id+","+e.slot+","+e.lane+","+e.original+","+(e.towardsEnd?1:0)+","+
                        F(lane.m_length)+","+V(e.witness[0])+","+V(e.witness[16]));
                }
            }
        }
        private void CloseStreetFiles(){
            if(guard==null)return;
            if(streetStock!=null)streetStock.Dispose();
#if CITY_CURB_FREEZE
            if(parkedLog!=null)parkedLog.Dispose();
#endif
#if CITY_CHANNEL
            if(inside!=null)inside.Dispose();
#endif
#if CITY_WEST
            if(inlet!=null)inlet.Dispose();
#endif
#if CITY_RAIL
#if CITY_END_GUARD
            if(intent!=null)intent.Dispose();
            if(terminalLog!=null)terminalLog.Dispose();
#endif
            if(railLog!=null)railLog.Dispose();
            if(exposure!=null)exposure.Dispose();
            if(nearDivider!=null)nearDivider.Dispose();
#endif
#if CITY_TURN
            if(sideTurn!=null)sideTurn.Dispose();
#endif
            guard.Dispose();positions.Dispose();queries.Dispose();events.Dispose();pathAudit.Dispose();
            ownership.Dispose();decode.Dispose();
            repaths.Dispose();
            footprints.Dispose();
            protection.Dispose();
            Host.Log("ROAD END state="+state+" finished="+finished+" hold="+retry+" scans="+scans);
        }
        private void StreetStep(){
            if(street==null||tick==0)return;
            ObserveStock();
#if CITY_ARRIVAL
            if(tick==32)Arrival.Inspect(street,state,tick);
#endif
            // Sample real vehicle bodies every tick. Save detailed witnesses
            // every fourth tick. This clearance path cannot request a loan.
            bool gated=state==Street.Withdrawn||state==Street.Reserved;
            bool scan=tick%32==0;
            Reading r=new Reading();
            if(scan){street.Verify(state);Reservations(ref r);scans++;}
#if CITY_RAIL
            bool due=BeforeRail();
            if(due&&!scan){street.Verify(state);Reservations(ref r);}
            if((scan||due)&&r.allocation==0)r.invalid++;
            Physical(ref r,tick%4==0,true);
#if CITY_CURB_FREEZE
            CountCurb(scan);
#endif
#else
            Physical(ref r,tick%4==0,scan||gated);
#endif
            bool available=missingUntil<0||tick>=missingUntil;
#if CITY_RAIL
            AdvanceRail(due,scan,available,r);
#endif
            if(gated){
                protection.WriteLine(tick+","+state+","+(returning?1:0)+","+(first?1:0)+","+(available?1:0)+","+
                    r.live+","+r.parked+","+r.onPath+","+(scan?1:0)+","+r.invalid+","+r.pending+","+r.matches);
                // Cancel accumulated dwell, even on a one-frame crossing between scans.
                // Never invert or reopen until a fresh, continuous dwell succeeds.
                if(!available||!r.Empty){
                    clearHits=0;
                    if(first){Note("PROTECTED_HOLD",state,r);first=false;retry=true;}
                }
            }
            if(!scan)return;
            FollowRepairs();
            if(tick%512==0){guard.Flush();positions.Flush();pathAudit.Flush();protection.Flush();}
            clearHits=(available&&gated&&r.Empty)?clearHits+1:0;
            guard.WriteLine(tick+","+state+","+(returning?1:0)+","+r.live+","+r.parked+","+r.onPath+","+r.allocation+","+
                  r.matches+","+r.pending+","+r.invalid+","+r.example+","+(available?1:0)+","+clearHits+","+r.disputed);
#if CITY_FILM
            Host.Observations(tick,r.live+r.parked,r.matches,r.invalid+r.pending);
#endif
            if(shadow){
                if(tick==128)Query(false);
                if(tick>=street.requestAt+Math.Max(128,street.missingAt)&&tick%128==0&&tick<=duration-256)Redirect();
                return;
            }
            if(state==Street.Base){
                if(!finished&&tick>=street.requestAt){
                    if(!CanWithdraw(false,r))return;
                    Set(Street.Withdrawn,"WITHDRAW",r);withdrawals++;
                    if(street.inject){missingUntil=tick+street.missingAt;Note("DROP",state,r);}
                }else if(tick==128||finished&&tick==entered+128)Query(false);
                return;
            }
            if(state==Street.Borrowed){
#if CITY_WEST
                inlet.Sample(tick);
#endif
#if CITY_TURN
                sideTurn.Inspect(tick);
#endif
#if CITY_CHANNEL
                inside.Sample(tick);
#endif
                if(tick==entered+128){Query(true);Network("-borrowed");}
                if(tick-entered>=street.holdFor&&CanWithdraw(true,r)){
                    returning=true;Set(Street.Reserved,"RETURN_WITHDRAW",r);withdrawals++;
#if CITY_CURB
                    if(Admission.Enabled)Admission.End(street);
#endif
                }
                return;
            }
            if(!available){Note("NO_SIGNAL",state,r);return;}
            if(!first&&r.matches>0&&tick-entered>=128&&tick%128==0)Redirect();
            if(!first&&!returning&&state==Street.Withdrawn&&tick>=duration-street.holdFor-1536){
#if CITY_RAIL
                if(railStep!=0)return;
#endif
                // Cancel without ever setting the opposite direction. No movement
                // has begun, so existing users may keep their original routes.
                AboutToChange();
                street.Apply(state,Street.Base);
#if CITY_ARRIVAL
                Arrival.Inspect(street,Street.Base,tick);
#endif
                Note("CANCEL_SAME_DIRECTION",Street.Base,r);
#if CITY_CURB_FREEZE
                Parking.Toggle(false);
#endif
                state=Street.Base;entered=tick;finished=true;return;
            }
            if(clearHits<2)return;
            if(!first){
                first=true;entered=tick;
                Note(retry?"REARM":"CLEAR_WAIT",state,r);retry=false;return;
            }
            if(state==(returning?Street.Reserved:Street.Withdrawn)){
#if CITY_RAIL
                if(railStep!=RailTarget)return;
#endif
                if(tick-entered>=416)Set(returning?Street.Withdrawn:Street.Reserved,"INVERT_CLOSED",r);
                return;
            }
            if(tick-entered<128)return;
            Set(returning?Street.Base:Street.Borrowed,returning?"RESTORED":"OPEN",r);
            first=false;
            if(returning)finished=true;
        }
        // Probe only the pathfinder, with no vehicle attached. Freed immediately.
        // Natural vehicle use of the lane is audited separately by the witness table.
        private void Query(bool loan){
            street.Access(state,tick);
            var a=street.links[loan?0:street.links.Length-1];
            var b=street.links[loan?street.links.Length-1:0];
            var start=new PathUnit.Position{m_segment=a.id,m_lane=a.slot,m_offset=(byte)(a.towardsEnd==loan?36:219)};
            var end=new PathUnit.Position{m_segment=b.id,m_lane=b.slot,m_offset=(byte)(b.towardsEnd==loan?219:36)};
            var pm=Singleton<PathManager>.instance;
            var rand=new ColossalFramework.Math.Randomizer((uint)(tick+5));
            uint path;
            if(!pm.CreatePath(out path,ref rand,Singleton<SimulationManager>.instance.m_currentBuildIndex,start,end,
                NetInfo.LaneType.Vehicle,VehicleInfo.VehicleType.Car,VehicleInfo.VehicleCategory.PassengerCar,5000f))
                throw new Exception("Path request rejected");
            try{
                pm.WaitForAllPaths();
                var pool=pm.m_pathUnits.m_buffer;
                uint current=path;
                bool ready=(pool[path].m_pathFindFlags&PathUnit.FLAG_READY)!=0;
                string line=tick+","+state+","+a.id+","+b.id+","+(ready?1:0)+",";
                if(!ready)queries.WriteLine(line+current+",0,0,0,0");
                int limit=0;
                while(ready&&current>0&&limit++<48){
                    for(int i=0;i<pool[current].m_positionCount;i++){
                        var p=pool[current].GetPosition(i);
                        queries.WriteLine(line+current+","+p.m_segment+","+p.m_lane+","+PathManager.GetLaneID(p)+","+p.m_offset);
                    }
                    current=pool[current].m_nextPathUnit;
                }
                queries.Flush();
                Host.Log("Route request "+tick+" "+a.id+"->"+b.id+" ready="+ready);
            }finally{pm.ReleasePath(path);}
        }
    }
}
