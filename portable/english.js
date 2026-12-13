// The voice takes phonemes. Only the spoken copy expands numbers and units.
const digits="zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ")
const tens="twenty thirty forty fifty sixty seventy eighty ninety".split(" ")
const unit={x:"time","×":"time",s:"second",ms:"millisecond"}
const spell=n=>[...n].map(c=>digits[c]).join(" ")

function cardinal(n) {
  if(n<20)return digits[n]
  const base=n<100?10:n<1000?100:1000
  const count=Math.floor(n/base)
  const head=base===10?tens[count-2]:cardinal(count)+(base===100?" hundred":" thousand")
  return head+(n%base?" "+cardinal(n%base):"")
}

export function spokenText(text) {
  return text.replace(/[-−](?=\d)/g," minus ").replace(/(\d)[x×](?=\d)/gi,"$1 times ")
    .replace(/(\d+(?:\.\d+)*)(?:\s*(ms\b|s\b|x\b|×))?/g,(_,value,suffix)=>{
      const [whole,...rest]=value.split(".")
      const first=whole.length>6||/^0\d/.test(whole)?spell(whole):cardinal(Number(whole))
      const name=suffix?" "+unit[suffix]+(value==="1"?"":"s"):""
      return " "+[first,...rest.map(spell)].join(" point ")+name+" "
    }).replace(/\s+/g," ").replace(/ ([.,;:!?])/g,"$1").trim()
}

const letters="ˈA bˈi sˈi dˈi ˈi ˈɛf ʤˈi ˈAʧ ˈI ʤˈA kˈA ˈɛl ˈɛm ˈɛn ˈO pˈi kjˈu ˈɑɹ ˈɛs tˈi jˈu vˈi dˈʌbəljˌu ˈɛks wˈI zˈi".split(" ")
const symbols={"+":"plus","/":"slash","=":"equals","&":"and","%":"percent","@":"at","#":"hash","_":"underscore"}

export function pronounce(text,words) {
  const clean=spokenText(text).normalize("NFKD").replace(/\p{M}/gu,"").replaceAll("’","'")
    .replace(/([a-z])([A-Z])/g,"$1 $2")
    .replace(/[+/=&%@#_]/g,c=>" "+symbols[c]+" ")
  const parts=clean.match(/[A-Za-z]+(?:'[A-Za-z]+)*|[.,;:!?]|\p{L}/gu)||[]
  return parts.map(part=>{
    if(/^[.,;:!?]$/.test(part))return part
    const key=part.toLowerCase()
    if(Object.hasOwn(words,key))return words[key]
    if(key.endsWith("ies")&&words[key.slice(0,-3)+"y"])return words[key.slice(0,-3)+"y"]+"z"
    // Spell unfamiliar names and abbreviations rather than dropping them.
    if(!/^[a-z']+$/.test(key))throw Error("English voice only")
    return [...key.replaceAll("'","")].map(c=>letters[c.charCodeAt(0)-97]).join(" ")
  }).join(" ").replace(/ ([.,;:!?])/g,"$1")
}
