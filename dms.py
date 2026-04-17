import heapq
import networkx as nx
import matplotlib.pyplot as plt

def dijkstra(graph, start):
    distances = {node: float('infinity') for node in graph}
    previous_nodes = {node: None for node in graph}
    distances[start] = 0
    priority_queue = [(0, start)]

    while priority_queue:
        current_distance, current_node = heapq.heappop(priority_queue)

        if current_distance > distances[current_node]:
            continue

        for neighbor, weight in graph[current_node]:
            distance = current_distance + weight
            if distance < distances[neighbor]:
                distances[neighbor] = distance
                previous_nodes[neighbor] = current_node
                heapq.heappush(priority_queue, (distance, neighbor))

    return distances, previous_nodes

def reconstruct_path(prev, start, end):
    path = []
    at = end
    while at is not None:
        path.insert(0, at)
        at = prev[at]
    return path if path[0] == start else []

# City map
city_map = {
    'Yelahanka': [('Yeshwantpur', 4), ('Kengeri', 2)],
    'Yeshwantpur': [('Yelahanka', 4), ('Kengeri', 5), ('Mallathahalli', 10), ('Rajajinagar', 3)],
    'Kengeri': [('Yelahanka', 2), ('Yeshwantpur', 5), ('Mallathahalli', 3), ('Sumanahalli', 2)],
    'Mallathahalli': [('Yeshwantpur', 10), ('Kengeri', 3), ('Sumanahalli', 4)],
    'Rajajinagar': [('Yeshwantpur', 3), ('MG Road', 6)],
    'MG Road': [('Rajajinagar', 6), ('Sumanahalli', 8)],
    'Sumanahalli': [('MG Road', 8), ('Mallathahalli', 4), ('Kengeri', 2)]
}

# Run Dijkstra
source=input("Enter the source  ")
target=input("Enter the destination  ")

print("src"+source)
print("destination"+target)
distances, previous = dijkstra(city_map, source)
shortest_path = reconstruct_path(previous, source, target)

print(f"\nShortest path from {source} to {target}:")
print(" -> ".join(shortest_path))
print(f"Total distance: {distances[target]}")

# Create the graph
G = nx.Graph()
for node in city_map:
    for neighbor, weight in city_map[node]:
        G.add_edge(node, neighbor, weight=weight)

# Positioning the nodes
pos = nx.spring_layout(G, seed=42)

# Draw all nodes
plt.figure(figsize=(12, 9))
nx.draw_networkx_nodes(G, pos, node_color='lightgreen', node_size=3000)
nx.draw_networkx_labels(G, pos, font_size=12, font_weight='bold')

# Draw all edges
nx.draw_networkx_edges(G, pos, edgelist=G.edges(), edge_color='black')

# Highlight shortest path
highlight_edges = list(zip(shortest_path, shortest_path[1:]))
nx.draw_networkx_edges(G, pos, edgelist=highlight_edges, edge_color='red', width=3)

# Draw edge weights
edge_labels = nx.get_edge_attributes(G, 'weight')
nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_color='blue', font_size=12)

plt.title(f"Shortest Path from {source} to {target}", fontsize=16)
plt.axis('off')
plt.tight_layout()
plt.show()