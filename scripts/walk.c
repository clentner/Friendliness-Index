/* Reverse bounded Dijkstra. Vertex identity is an OSM node, never a coordinate. */
#include <stdlib.h>
#include <math.h>
typedef struct {int to, next; double meters;} Edge;
typedef struct {int v; double d;} Entry;
__declspec(dllexport) int walk(int n,int m,int *pairs,double *length,
    int np,int *poi,double *offset,int nq,int *query,double *tail,double *out) {
    int *head=calloc(n,sizeof(int)), *first=calloc(n,sizeof(int)),
        *next=calloc(nq,sizeof(int)), *seen=calloc(n,sizeof(int));
    double *best=malloc(n*sizeof(double));
    Edge *edges=malloc((2*m+1)*sizeof(Edge));
    Entry *heap=malloc((2*m+2)*sizeof(Entry));
    if(!head||!first||!next||!seen||!best||!edges||!heap) return -1;
    for(int i=0;i<2*m;i++){
        int v=pairs[i];
        edges[i+1]=(Edge){pairs[i^1],head[v],length[i/2]};
        head[v]=i+1;
    }
    for(int i=0;i<nq;i++){
        next[i]=first[query[i]];
        first[query[i]]=i+1;
    }
    for(int p=0;p<np;p++){
        int count=1, start=poi[p];
        best[start]=offset[p]; seen[start]=p+1;
        heap[1]=(Entry){start,offset[p]};
        while(count){
            Entry item=heap[1],last=heap[count--];
            int j=1;
            while(2*j<=count){
                int child=2*j;
                if(child<count && heap[child+1].d<heap[child].d) child++;
                if(last.d<=heap[child].d) break;
                heap[j]=heap[child]; j=child;
            }
            heap[j]=last;
            int v=item.v;
            if(item.d>best[v]) continue;
            for(int q=first[v];q;q=next[q-1]){
                double d=item.d+tail[q-1];
                if(d<=800) out[q-1]+=exp(-d/120);
            }
            for(int e=head[v];e;e=edges[e].next){
                int w=edges[e].to;
                double d=item.d+edges[e].meters;
                if(d>800 || (seen[w]==p+1 && d>=best[w])) continue;
                best[w]=d; seen[w]=p+1;
                j=++count;
                while(j>1 && heap[j/2].d>d){
                    heap[j]=heap[j/2]; j/=2;
                }
                heap[j]=(Entry){w,d};
            }
        }
    }
    free(head);free(first);free(next);free(seen);free(best);free(edges);free(heap);
    return 0;
}

/* A graph vertex can snap to only a handful of nearby pixel centers. */
__declspec(dllexport) void nearest(int n,double *xy,double scale,int side,int *nodes,double *dist){
    double radius=32/scale;
    for(int v=0;v<n;v++){
        double x=xy[2*v]-.5,y=xy[2*v+1]-.5;
        int x0=(int)ceil(x-radius),y0=(int)ceil(y-radius);
        for(int r=y0;r<=y+radius;r++) for(int c=x0;c<=x+radius;c++){
            if(r<0 || r>=side || c<0 || c>=side) continue;
            int i=r*side+c;
            double d=(x-c)*(x-c)+(y-r)*(y-r);
            if(d<dist[i] && d<=radius*radius){dist[i]=d;nodes[i]=v;}
        }
    }
}
