import axios from 'axios'

const apiClient = axios.create({
  baseURL: '/',
  withCredentials: true, //allows the browser to send and receive the session cookie
  headers: {
    'Content-Type': 'application/json',
  },
})

export default apiClient