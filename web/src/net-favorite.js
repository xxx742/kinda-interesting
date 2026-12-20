export const favoriteGold = dark => dark ? '#f5dc45' : '#817500';

export function articleTriangle({favorite=false,dark=false,fill,radius,alpha=1}){
 return {fill:favorite?favoriteGold(dark):fill,radius:favorite?radius*1.25:radius,alpha};
}
