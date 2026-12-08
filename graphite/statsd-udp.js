{
    "graphiteHost": "127.0.0.1",
    "graphitePort": 2003,
    "port": 8125,
    "flushInterval": 10000,
    // which percentiles to calculate for timers: gives upper_95 and upper_99 (median is p50)
    "percentThreshold": [95, 99],
    "servers": [
      { server: "./servers/udp", address: "0.0.0.0", port: 8125 }
    ]
}