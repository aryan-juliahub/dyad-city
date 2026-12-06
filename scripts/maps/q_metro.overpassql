[out:json][timeout:240];
area(3605400890)->.a;
(relation["route"="subway"](area.a););
out geom;
(node["railway"="station"]["station"="subway"](area.a);
 node["public_transport"="station"]["subway"="yes"](area.a););
out body;
