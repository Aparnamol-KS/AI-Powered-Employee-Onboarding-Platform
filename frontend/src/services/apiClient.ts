import axios from 'axios'

const apiClient = axios.create({
  baseURL: '/',
  withCredentials: true, //allows the browser to send and receive the session cookie
})

export default apiClient
