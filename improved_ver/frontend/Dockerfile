FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
ENV VITE_API_URL=http://localhost:8000
EXPOSE 5173
CMD ["npm", "run", "dev"]
