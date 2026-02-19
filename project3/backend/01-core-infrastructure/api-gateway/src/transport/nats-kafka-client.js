/**
 * NATS Transport Client
 * Real-time messaging via NATS (JetStream handles archival)
 *
 * Migrated from dual NATS+Kafka to NATS-only.
 *
 * Features:
 * - NATS for real-time processing (<1ms)
 * - JetStream for durability & replay
 * - Performance monitoring and metrics
 */

const { connect } = require('nats');
const EventEmitter = require('events');

// Simple console logger to avoid ES Module issues
const logger = {
    warn: (msg, data) => console.warn(`[TRANSPORT-WARN] ${msg}`, data || ''),
    debug: (msg, data) => console.log(`[TRANSPORT-DEBUG] ${msg}`, data || ''),
    info: (msg, data) => console.log(`[TRANSPORT-INFO] ${msg}`, data || ''),
    error: (msg, data) => console.error(`[TRANSPORT-ERROR] ${msg}`, data || '')
};

class NATSKafkaClient extends EventEmitter {
    constructor(config) {
        super();

        // Parse NATS servers (supports cluster)
        let natsServers = ['nats://suho-nats-server:4222'];  // Default fallback
        if (config.nats?.servers) {
            natsServers = Array.isArray(config.nats.servers) ? config.nats.servers : [config.nats.servers];
        } else if (process.env.NATS_URL) {
            natsServers = [process.env.NATS_URL];
        }

        this.config = {
            nats: {
                servers: natsServers,
                reconnectTimeWait: 250,
                maxReconnectAttempts: -1,
                pingInterval: 30000,
                ...config.nats
            }
        };

        // Clients
        this.natsClient = null;

        // Connection status
        this.status = {
            nats: { connected: false, lastError: null }
        };

        // Performance metrics
        this.metrics = {
            nats: { published: 0, errors: 0, avgLatency: 0 }
        };
    }

    /**
     * Initialize NATS connection
     */
    async initialize() {
        logger.info('Initializing NATS transport');

        try {
            await this.initializeNATS();

            // Start health monitoring
            this.startHealthMonitoring();

            logger.info('NATS transport initialized successfully');
            this.emit('ready');

        } catch (error) {
            logger.error('Failed to initialize NATS transport', { error });
            throw error;
        }
    }

    /**
     * Initialize NATS connection
     */
    async initializeNATS() {
        try {
            this.natsClient = await connect({
                servers: this.config.nats.servers,
                reconnectTimeWait: this.config.nats.reconnectTimeWait,
                maxReconnectAttempts: this.config.nats.maxReconnectAttempts,
                pingInterval: this.config.nats.pingInterval,
                verbose: false,
                pedantic: false,
                noEcho: true
            });

            // Event handlers
            this.natsClient.closed().then(() => {
                this.status.nats.connected = false;
                logger.warn('NATS connection closed');
                this.emit('nats_disconnected');
            });

            this.status.nats.connected = true;
            logger.info('NATS client connected successfully', {
                servers: this.config.nats.servers
            });

        } catch (error) {
            this.status.nats.lastError = error;
            logger.error('Failed to connect to NATS', { error });
            throw error;
        }
    }

    /**
     * Publish message via NATS
     */
    async publishHybrid(subject, topic, data, metadata = {}) {
        const startTime = Date.now();
        const results = { nats: null };

        try {
            // Prepare message envelope
            const messageEnvelope = {
                data: data,
                metadata: {
                    timestamp: Date.now(),
                    correlationId: metadata.correlationId,
                    userId: metadata.userId,
                    source: 'api-gateway',
                    ...metadata
                }
            };

            // Publish via NATS
            if (this.status.nats.connected) {
                try {
                    results.nats = await this.publishViaNATS(subject, messageEnvelope);
                } catch (error) {
                    results.nats = { error };
                }
            }

            // Update metrics
            const totalLatency = Date.now() - startTime;

            const success = results.nats?.success || false;
            if (success) {
                this.emit('message_published', {
                    subject,
                    results,
                    latency: totalLatency
                });
            }

            return {
                success,
                results,
                latency: totalLatency
            };

        } catch (error) {
            logger.error('Publish failed', { error, subject });
            throw error;
        }
    }

    /**
     * Publish via NATS (real-time processing)
     */
    async publishViaNATS(subject, messageEnvelope) {
        const startTime = Date.now();

        try {
            if (!this.status.nats.connected) {
                throw new Error('NATS not connected');
            }

            // Serialize message
            const serializedData = Buffer.isBuffer(messageEnvelope.data)
                ? messageEnvelope.data
                : Buffer.from(JSON.stringify(messageEnvelope), 'utf8');

            // Publish to NATS
            this.natsClient.publish(subject, serializedData);

            const latency = Date.now() - startTime;
            this.metrics.nats.published++;
            this.metrics.nats.avgLatency = (this.metrics.nats.avgLatency * 0.9) + (latency * 0.1);

            logger.debug('NATS message published', {
                subject,
                size: serializedData.length,
                latency
            });

            return { success: true, latency, transport: 'nats' };

        } catch (error) {
            this.metrics.nats.errors++;
            this.status.nats.lastError = error;
            logger.error('NATS publish failed', { error, subject });
            throw error;
        }
    }

    /**
     * Start health monitoring
     */
    startHealthMonitoring() {
        setInterval(() => {
            this.checkHealth();
        }, 30000); // Check every 30 seconds
    }

    /**
     * Check connection health
     */
    async checkHealth() {
        if (this.natsClient && !this.status.nats.connected) {
            try {
                logger.info('Attempting to reconnect to NATS');
                await this.initializeNATS();
            } catch (error) {
                logger.error('NATS reconnection failed', { error });
            }
        }

        // Emit health status
        this.emit('health_check', {
            nats: this.status.nats,
            metrics: this.metrics
        });
    }

    /**
     * Get connection status and metrics
     */
    getStatus() {
        return {
            connections: {
                nats: {
                    connected: this.status.nats.connected,
                    lastError: this.status.nats.lastError?.message,
                    servers: this.config.nats.servers
                }
            },
            metrics: {
                nats: {
                    ...this.metrics.nats,
                    successRate: this.metrics.nats.published /
                        (this.metrics.nats.published + this.metrics.nats.errors) || 0
                }
            }
        };
    }

    /**
     * Graceful shutdown
     */
    async shutdown() {
        logger.info('Shutting down NATS transport');

        try {
            if (this.natsClient) {
                await this.natsClient.close();
            }

            logger.info('NATS transport shutdown complete');
        } catch (error) {
            logger.error('Error during transport shutdown', { error });
        }
    }
}

module.exports = NATSKafkaClient;
