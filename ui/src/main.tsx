import { render } from 'preact'
import './tokens.css'
import './base.css'
import './parts/parts.css'
import './parts/keys.css'
import { App } from './app'

render(<App />, document.getElementById('app')!)
