import { useId } from 'react';
export function CityRoad() {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const buildings = [
    [0, 52, 140, 255], [100, 110, 105, 191], [194, 145, 78, 148], [263, 172, 62, 117],
    [322, 191, 49, 93], [367, 204, 37, 77], [402, 215, 28, 63],
  ];
  return <svg className="city-road" viewBox="0 0 1440 520" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id={id+"-city-sky"} x2="0" y2="1"><stop stopColor="#071321"/><stop offset=".64" stopColor="#24536a"/><stop offset="1" stopColor="#78939b"/></linearGradient>
      <linearGradient id={id+"-city-roadbed"} x2="0" y2="1"><stop stopColor="#263744"/><stop offset="1" stopColor="#080f18"/></linearGradient>
      <linearGradient id={id+"-city-haze"} x2="0" y2="1"><stop stopColor="#62d9ee" stopOpacity=".28"/><stop offset="1" stopColor="#62d9ee" stopOpacity="0"/></linearGradient>
    </defs>
    <path fill={"url(#"+id+"-city-sky)" } d="M0 0h1440v520H0z"/>
    <circle cx="950" cy="96" r="34" fill="#b5dbe1" opacity=".34"/>
    <g fill="#172c3b" stroke="#35576a" strokeWidth="1.5">
      {[false, true].map(mirror => <g key={String(mirror)} transform={mirror ? 'translate(1440 0) scale(-1 1)' : undefined}>
        {buildings.map(([x,y,w,h], index) => <g key={x}>
          <path d={'M'+x+' '+(y+h)+' V'+y+' l'+w+' '+(index%2 ? -8 : 8)+' v'+h+' z'} />
          {Array.from({length: Math.floor(h/19)-1}, (_, row) =>
            Array.from({length: Math.max(1, Math.floor(w/19)-1)}, (_, col) =>
              <rect key={row+'-'+col} x={x+9+col*18} y={y+14+row*17} width="6" height="8"
                fill={(row*7+col*3+index)%5 === 0 ? '#edb66a' : '#54a8bf'} opacity={(row+col)%3 ? .45 : .8} stroke="none"/>))}
        </g>)}
      </g>)}
    </g>
    <path d="M0 290 L605 266 H835 L1440 290 V520 H0z" fill="#142430"/>
    <path d="M604 266 H836 L1440 520 H0z" fill={"url(#"+id+"-city-roadbed)" }/>
    <g fill="none" strokeLinecap="round">
      <path d="M604 267 L0 520 M836 267 L1440 520" stroke="#80a6b3" strokeWidth="4"/>
      <path d="M625 269 L260 520 M815 269 L1180 520" stroke="#e4b56d" strokeWidth="2.5" opacity=".85"/>
      <path d="M671 269 L470 520 M769 269 L970 520 M720 269 V520" stroke="#b2cbd3" strokeWidth="3" strokeDasharray="12 15"/>
      {[0,1].map(side => <g key={side} transform={side ? 'translate(1440 0) scale(-1 1)' : undefined}>
        {[0,1,2,3,4].map(i => {
          const x=50+i*120, base=340-i*15, top=base-(110-i*13);
          return <g key={i}><path d={'M'+x+' '+base+' V'+top+' l18 -7'} stroke="#607d8b" strokeWidth={4-i*.45}/>
            <path d={'M'+(x+14)+' '+(top-7)+' h12'} stroke="#ffc877" strokeWidth="4"/></g>;
        })}
      </g>)}
    </g>
    <path fill={"url(#"+id+"-city-haze)" } d="M0 225h1440v105H0z"/>
  </svg>;
}

export function FrontCar() {
  return <svg viewBox="0 0 360 150" aria-hidden="true">
    <defs><linearGradient id="car-metal" x2="0" y2="1"><stop stopColor="#6a99ad"/><stop offset=".4" stopColor="#29485c"/><stop offset="1" stopColor="#101c29"/></linearGradient></defs>
    <path d="M28 99 L46 70 84 56 115 20 Q180 4 245 20 L276 56 314 70 332 99 326 130 H34z" fill="url(#car-metal)" stroke="#86a9b7" strokeWidth="3"/>
    <path d="M99 56 L124 27 Q180 17 236 27 L261 56z" fill="#0c2334" stroke="#5e879a" strokeWidth="2"/>
    <path d="M48 78 l72 9 -10 13 -64 -8z M312 78 l-72 9 10 13 64 -8z" fill="#80efff"/>
    <path d="M120 102 h120 l-12 19 H132z" fill="#07121d" stroke="#42657a" strokeWidth="2"/>
    <path d="M40 113 v22 h34 v-12 M320 113 v22 h-34 v-12" fill="#101923" stroke="#263c4c" strokeWidth="4"/>
    <path d="M143 110 h74 M149 116 h62" stroke="#496475" strokeWidth="2"/>
  </svg>;
}
