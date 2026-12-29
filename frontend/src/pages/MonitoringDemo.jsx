import { useEffect, useRef } from 'react'
import room from './monitoring.png'
import './MonitoringDemo.css'

export default function MonitoringDemo() {
  const camera = useRef(null)
  useEffect(() => {
    const node = camera.current
    function follow({clientX,clientY}) {
      const x = clientX / window.innerWidth
      const y = clientY / window.innerHeight
      node.style.transform = 'rotate(' + (12*y-6*x-6) + 'deg)'
    }
    window.addEventListener('pointermove',follow)
    window.addEventListener('pointerdown',follow)
    return () => {
      window.removeEventListener('pointermove',follow)
      window.removeEventListener('pointerdown',follow)
    }
  }, [])

  return <div className="room-demo">
    <div className="room-frame">
      <img src={room} alt="A CCTV operator watching an office on a surveillance monitor" />
      <svg viewBox="0 0 1536 1024" aria-hidden="true">
        <defs>
          <linearGradient id="wall" x2="1" y2="0">
            <stop stopColor="#07131e"/><stop offset=".5" stopColor="#132433"/><stop offset="1" stopColor="#091722"/>
          </linearGradient>
          <clipPath id="body"><path d="M165 143L179 137Q213 107 263 121L442 165Q483 175 464 222L432 285Q421 307 375 301L230 263Q175 251 173 195L165 190Z"/></clipPath>
          <clipPath id="mount"><path d="M75 0H271V50Q270 72 214 77V192H146V63L75 54Z"/></clipPath>
        </defs>
        <path fill="url(#wall)" d="M143 94L492 94V322H143Z"/>
        <image href={room} width="1536" height="1024" clipPath="url(#mount)"/>
        <g className="room-camera" ref={camera}>
          <image href={room} width="1536" height="1024" clipPath="url(#body)"/>
          <circle cx="392" cy="236" r="6" fill="#5affdb" className="room-led"/>
        </g>
        <path d="M128 407H798" stroke="#76f8ff" strokeWidth="3" className="room-scan"/>
        <path d="M556 493h-20v20m56-20h20v20m-76 128v20h20m36 0h20v-20" fill="none" stroke="#65ffda" strokeWidth="5"/>
      </svg>
    </div>
    <div className="room-label">NorisVue </div>
  </div>
}
