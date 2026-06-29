FROM node:20-alpine

WORKDIR /app

# Install dependencies FIRST to leverage Docker cache
COPY package*.json ./
RUN npm install

# Copy rest of the files
COPY . .

# Expose Vite's default port
EXPOSE 5173

# Run the dev server
CMD ["npm", "run", "dev"]
