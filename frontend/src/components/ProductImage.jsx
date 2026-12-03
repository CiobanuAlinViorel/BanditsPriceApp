// One illustration per stock code in src/assets/products/<id>.svg; products without one show their initials.
const IMAGES = Object.fromEntries(
  Object.entries(import.meta.glob('../assets/products/*.svg', { eager: true, query: '?url', import: 'default' })).map(
    ([path, url]) => [path.split('/').pop().replace(/\.svg$/, ''), url],
  ),
)

const initials = (name) =>
  name
    .split(' ')
    .filter((word) => /^[A-Za-z]/.test(word))
    .slice(0, 2)
    .map((word) => word[0])
    .join('')
const hue = (id) => [...id].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7)

export default function ProductImage({ product, className = '', children }) {
  const src = IMAGES[product.id]
  return (
    <div className={`thumb ${className}`} style={{ '--h': hue(product.id) }}>
      {src ? <img src={src} alt="" draggable="false" /> : initials(product.name)}
      {children}
    </div>
  )
}
