[out:json][timeout:240];
area(3605400890)->.a;
(relation["boundary"="administrative"]["admin_level"="8"](area.a);
 relation["boundary"="administrative"]["admin_level"="9"](area.a);
 relation(5400890););
out geom;
