type Coordinate = [number, number]
export type Overlay = object
type Bounds = object
export interface MapInstance {
  add(overlays: Overlay[]): void
  remove(overlays: Overlay[]): void
  setFitView(overlays: Overlay[], immediate: boolean, padding: number[], maxZoom: number): void
  setCenter(position: Coordinate): void
  panTo(position: Coordinate, duration?: number): void
  setBounds(bounds: Bounds, immediate?: boolean, padding?: number[]): void
  lngLatToContainer(position: Coordinate): { getX(): number; getY(): number }
  getZoom(): number
  setZoom(zoom: number): void
  on(event: 'complete' | 'mapmove' | 'moveend' | 'zoomchange' | 'zoomend' | 'click', callback: () => void): void
  destroy(): void
}
export interface Amap {
  Bounds: new (southWest: Coordinate, northEast: Coordinate) => Bounds
  Map: new (container: HTMLElement, options: object) => MapInstance
  Marker: new (options: { position: Coordinate; title?: string; content?: HTMLElement; anchor?: 'bottom-center' | 'center' }) => Overlay
  Polyline: new (options: { path: Coordinate[]; strokeColor: string; strokeWeight: number; strokeStyle: string }) => Overlay
}

const browser = window as Window & {
  AMap?: Amap
  _AMapSecurityConfig?: { serviceHost: string }
}
let pending: Promise<Amap> | undefined

/** 同一页面只加载一次 SDK，失败后可以重新发起加载。 */
export function loadAmap(key: string): Promise<Amap> {
  if (browser.AMap) return Promise.resolve(browser.AMap)
  if (pending) return pending
  browser._AMapSecurityConfig = { serviceHost: location.origin + '/_AMapService' }
  pending = new Promise<Amap>((resolve, reject) => {
    const script = document.createElement('script')
    const url = new URL('https://webapi.amap.com/maps')
    url.search = new URLSearchParams({ v: '2.0', key }).toString()
    script.src = url.href
    script.async = true
    const timeout = window.setTimeout(fail, 12000)
    function fail() {
      window.clearTimeout(timeout)
      script.remove()
      reject(new Error('高德地图 SDK 加载失败'))
    }
    script.onerror = fail
    script.onload = () => {
      window.clearTimeout(timeout)
      if (browser.AMap?.Map) resolve(browser.AMap)
      else fail()
    }
    document.head.append(script)
  }).catch(error => {
    pending = undefined
    throw error
  })
  return pending
}
