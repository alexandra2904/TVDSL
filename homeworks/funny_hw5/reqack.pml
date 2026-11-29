#define idle (st == 0)
#define req  (st == 1)
#define ack  (st == 2)
#define err  (st == 3)
byte st = 0;

active proctype M() {
  do
  :: atomic { st == 0 -> st = 1 }
  :: atomic { st == 1 -> st = 1 }
  :: atomic { st == 1 -> st = 2 }
  :: atomic { st == 2 -> st = 0 }
  od
}
ltl p1 { [] !err }
ltl p2 { [] (idle -> X req) }
ltl p3 { [] (req -> X (req || ack)) }
ltl p4 { [] (req -> <> ack) }
