import React from 'react';
// 12-17 (user): an in-progress line ends in three dots that light up in turn, so 正在… never reads as a finished, empty result.
// Pure CSS; screen readers get a plain ellipsis.
export default function AnimDots(){
 return <span className="anim-dots" aria-label="…"><i aria-hidden="true">.</i><i aria-hidden="true">.</i><i aria-hidden="true">.</i></span>;
}
