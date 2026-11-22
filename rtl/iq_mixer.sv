`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 11/21/2026 04:45:31 PM
// Design Name: 
// Module Name: iq_mixer
// Project Name: 
// Target Devices: 
// Tool Versions: 
// Description: 
// 
// Dependencies: 
// 
// Revision:
// Revision 0.01 - File CreatedAdditional Comments:
// 
//////////////////////////////////////////////////////////////////////////////////

module iq_mixer(
    input logic clk,
    input logic rst,
    
    input logic in_valid,
    input logic [15:0] adc_in,
    
    output logic fir_start,
    output logic signed [15:0] i_reg [0:19],
    output logic signed [15:0] q_reg [0:19]
    );
    
    
    logic [3:0] phase;
    
    logic signed [16:0] adc_extended;
    
    assign adc_extended = $signed(adc_in); 
    
    
    always_ff @(posedge clk) begin
        if(rst) begin
            phase <= 4'b0001;
            
            for(int i = 0; i < 20; i++) begin
                i_reg[i] <= 16'sd0;
                q_reg[i] <= 16'sd0;
            end
            
        end
        else begin
            fir_start <= in_valid & phase[0];  //FIR trigger
            if (in_valid) begin
                phase <= (phase << 1) | (phase >> 3); // shift ROL
                case(phase) // splits signal into I and Q comp
                    4'b0001: begin
                        i_reg[0] <= adc_extended;
                        q_reg[0] <= 16'b0;
                    end
                    4'b0010: begin
                        i_reg[0] <= 16'b0;
                        q_reg[0] <= -adc_extended;
                    end
                    4'b0100: begin
                        i_reg[0] <= -adc_extended;
                        q_reg[0] <= 16'b0;
                    end
                    4'b1000: begin
                        i_reg[0] <= 16'b0;
                        q_reg[0] <= adc_extended;
                    end
                    default: begin
                        // this should never run. at least under normal circustances
                        i_reg[0] <= 16'b0;
                        q_reg[0] <= 16'b0;
                    end
                endcase
                
                for(int i = 19; i > 0; i--) begin
                    i_reg[i] <= i_reg[i-1];
                    q_reg[i] <= q_reg[i-1];
                end
            end
            
        end
    end    
endmodule
